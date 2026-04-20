"""Audio pipeline — ElevenLabs integration + FFmpeg mixer.

Provides wrappers for:
- Video analysis via GPT-4o vision (scene description, dialogue guess, SFX description, music mood)
- ElevenLabs Text-to-Speech, Sound Effects, and Music generation
- FFmpeg-based multi-layer audio mixing with EQ, reverb, pitch, pan, compression
"""

from __future__ import annotations

import base64
import json
import subprocess
import tempfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator

AUDIO_OUTPUTS_DIR = Path(__file__).resolve().parent / "outputs_audio"

ELEVENLABS_TTS_MODELS = [
    ("eleven_v3", "Eleven v3 (most expressive)"),
    ("eleven_multilingual_v2", "Multilingual v2 (29 languages)"),
    ("eleven_flash_v2_5", "Flash v2.5 (low latency)"),
    ("eleven_turbo_v2_5", "Turbo v2.5"),
]

ELEVENLABS_SFX_MODELS = [
    ("eleven_text_to_sound_v2", "Sound Effects v2"),
]

VOICE_PRESETS = {
    "Auto (from analysis)": None,
    "George (warm narrator)": "JBFqnCBsd6RMkjVDRZzb",
    "Rachel (calm female)": "21m00Tcm4TlvDq8ikWAM",
    "Adam (deep male)": "pNInz6obpgDQGcFmaJgB",
    "Bella (young female)": "EXAVITQu4vr4xnSDxMaL",
}


@dataclass
class AudioLayerSettings:
    """Per-layer mixing controls."""
    volume_pct: int = 100
    bass_db: float = 0.0
    mid_db: float = 0.0
    treble_db: float = 0.0
    reverb_amount: float = 0.0
    reverb_decay: float = 0.4
    pitch_semitones: float = 0.0
    pan: float = 0.0  # -1.0 left, 0.0 center, 1.0 right
    fade_in_sec: float = 0.0
    fade_out_sec: float = 0.0
    offset_sec: float = 0.0


@dataclass
class MixerSettings:
    """Master mixer controls."""
    master_volume_pct: int = 100
    normalize: bool = True
    compress: bool = False
    compress_threshold_db: float = -20.0
    compress_ratio: float = 4.0


@dataclass
class AudioProject:
    """Tracks generated audio layers and mixer state."""
    video_path: str = ""
    video_metadata: dict[str, Any] = field(default_factory=dict)
    analysis: dict[str, Any] = field(default_factory=dict)
    sfx_path: str = ""
    voice_path: str = ""
    music_path: str = ""
    sfx_settings: AudioLayerSettings = field(default_factory=AudioLayerSettings)
    voice_settings: AudioLayerSettings = field(default_factory=AudioLayerSettings)
    music_settings: AudioLayerSettings = field(default_factory=AudioLayerSettings)
    mixer: MixerSettings = field(default_factory=MixerSettings)


# ---------------------------------------------------------------------------
# Video analysis (GPT-4o vision)
# ---------------------------------------------------------------------------

def _extract_video_frames(video_path: str | Path, max_frames: int = 6) -> list[str]:
    """Extract evenly-spaced frames from a video as base64 JPEG strings."""
    try:
        import imageio_ffmpeg
        ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        ffmpeg_exe = "ffmpeg"

    video_path = Path(video_path)
    probe_cmd = [
        ffmpeg_exe, "-i", str(video_path),
        "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=nb_frames,duration",
        "-of", "json",
    ]
    # Fallback: just grab frames at regular intervals
    frames: list[str] = []
    with tempfile.TemporaryDirectory() as tmp:
        out_pattern = str(Path(tmp) / "frame_%03d.jpg")
        cmd = [
            ffmpeg_exe, "-y", "-i", str(video_path),
            "-vf", f"fps=1,scale=512:-1",
            "-frames:v", str(max_frames),
            "-q:v", "5",
            out_pattern,
        ]
        subprocess.run(cmd, capture_output=True, timeout=30)
        for frame_file in sorted(Path(tmp).glob("frame_*.jpg")):
            data = frame_file.read_bytes()
            frames.append(base64.b64encode(data).decode("ascii"))
    return frames[:max_frames]


def detect_has_audio(video_path: str | Path) -> bool:
    """Check whether a video file contains an audio stream."""
    try:
        import imageio_ffmpeg
        ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        ffmpeg_exe = "ffprobe"

    probe_exe = ffmpeg_exe.replace("ffmpeg", "ffprobe") if "ffmpeg" in ffmpeg_exe else "ffprobe"
    cmd = [
        probe_exe, "-v", "error",
        "-select_streams", "a:0",
        "-show_entries", "stream=codec_type",
        "-of", "csv=p=0",
        str(video_path),
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        return "audio" in (result.stdout or "").lower()
    except Exception:
        return False


def analyze_video_for_audio(
    api_key: str,
    video_path: str | Path,
    original_prompt: str = "",
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Use GPT-4o vision to describe a video for audio generation.

    Returns dict with keys:
    - scene_description: what's happening visually
    - sfx_description: ambient/SFX text for ElevenLabs SFX API
    - dialogue_guess: plausible dialogue if characters appear to speak
    - music_mood: mood/genre description for music generation
    - has_audio: whether the source video already has audio
    """
    from openai import OpenAI

    frames = _extract_video_frames(video_path, max_frames=6)
    if not frames:
        return {
            "scene_description": "Could not extract frames from video.",
            "sfx_description": "",
            "dialogue_guess": "",
            "music_mood": "",
            "has_audio": detect_has_audio(video_path),
        }

    meta_context = ""
    if metadata:
        meta_context = (
            f"\nOriginal animation prompt: {metadata.get('prompt', metadata.get('original_user_prompt', ''))}"
            f"\nProvider: {metadata.get('provider', '')} | Model: {metadata.get('model_label', '')}"
            f"\nAsset type: {metadata.get('asset_type', 'Postcard')}"
        )
    if original_prompt:
        meta_context += f"\nUser's original prompt: {original_prompt}"

    system_msg = (
        "You are an audio director analyzing a short AR postcard animation video. "
        "Your job is to describe what audio should accompany this video. "
        "Respond in JSON with exactly these keys:\n"
        '- "scene_description": 1-2 sentences describing the visual scene\n'
        '- "sfx_description": A concise prompt for generating ambient sound effects '
        "(e.g. 'ocean waves crashing gently with distant seagulls and light breeze'). "
        "Be specific about sounds, not visuals.\n"
        '- "dialogue_guess": If any character/figure appears to speak or move their mouth, '
        "write 1-3 short sentences of plausible dialogue matching the scene energy. "
        "If no one is speaking, set this to an empty string.\n"
        '- "music_mood": A short music direction (genre, mood, tempo, instruments) '
        "for background scoring (e.g. 'upbeat tropical pop, ukulele and steel drums, 120 BPM')\n"
        "Only return valid JSON. No markdown fences."
    )

    content_parts: list[dict[str, Any]] = [
        {"type": "text", "text": f"Analyze this animation for audio design.{meta_context}"},
    ]
    for b64 in frames:
        content_parts.append({
            "type": "image_url",
            "image_url": {"url": f"data:image/jpeg;base64,{b64}", "detail": "low"},
        })

    client = OpenAI(api_key=api_key)
    response = client.chat.completions.create(
        model="gpt-4o",
        messages=[
            {"role": "system", "content": system_msg},
            {"role": "user", "content": content_parts},
        ],
        max_tokens=500,
        temperature=0.5,
    )

    raw = (response.choices[0].message.content or "").strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[-1].rsplit("```", 1)[0].strip()

    try:
        result = json.loads(raw)
    except json.JSONDecodeError:
        result = {
            "scene_description": raw[:300],
            "sfx_description": "",
            "dialogue_guess": "",
            "music_mood": "",
        }

    result["has_audio"] = detect_has_audio(video_path)
    return result


# ---------------------------------------------------------------------------
# ElevenLabs generation wrappers
# ---------------------------------------------------------------------------

def _collect_audio_bytes(audio_iter: Iterator[bytes]) -> bytes:
    return b"".join(audio_iter)


def generate_sfx(
    api_key: str,
    text: str,
    duration_seconds: float = 10.0,
    prompt_influence: float = 0.5,
    loop: bool = False,
    output_path: str | Path | None = None,
) -> Path:
    """Generate a sound effect clip via ElevenLabs."""
    text = (text or "").strip()
    if not text:
        raise ValueError("SFX description is empty. Analyze a video first or type a description.")

    from elevenlabs import ElevenLabs

    client = ElevenLabs(api_key=api_key)
    audio_iter = client.text_to_sound_effects.convert(
        text=text,
        duration_seconds=duration_seconds,
        prompt_influence=prompt_influence,
    )
    audio_bytes = _collect_audio_bytes(audio_iter)

    if output_path is None:
        AUDIO_OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_path = AUDIO_OUTPUTS_DIR / f"sfx_{ts}.mp3"
    else:
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

    output_path.write_bytes(audio_bytes)
    return output_path


DEFAULT_VOICE_ID = "JBFqnCBsd6RMkjVDRZzb"


def generate_voice(
    api_key: str,
    text: str,
    voice_id: str = DEFAULT_VOICE_ID,
    model_id: str = "eleven_v3",
    output_path: str | Path | None = None,
) -> Path:
    """Generate speech via ElevenLabs TTS."""
    text = (text or "").strip()
    if not text:
        raise ValueError("Dialogue text is empty. Analyze a video first or type dialogue.")
    voice_id = (voice_id or "").strip() or DEFAULT_VOICE_ID

    from elevenlabs import ElevenLabs

    client = ElevenLabs(api_key=api_key)
    audio_iter = client.text_to_speech.convert(
        text=text,
        voice_id=voice_id,
        model_id=model_id,
        output_format="mp3_44100_128",
    )
    audio_bytes = _collect_audio_bytes(audio_iter)

    if output_path is None:
        AUDIO_OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_path = AUDIO_OUTPUTS_DIR / f"voice_{ts}.mp3"
    else:
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

    output_path.write_bytes(audio_bytes)
    return output_path


def generate_music(
    api_key: str,
    prompt: str,
    duration_ms: int = 15000,
    output_path: str | Path | None = None,
) -> Path:
    """Generate background music via ElevenLabs Music API."""
    prompt = (prompt or "").strip()
    if not prompt:
        raise ValueError("Music description is empty. Analyze a video first or type a mood.")

    from elevenlabs import ElevenLabs

    client = ElevenLabs(api_key=api_key)
    audio_iter = client.music.compose(
        prompt=prompt,
        music_length_ms=duration_ms,
        output_format="mp3_44100_128",
    )
    audio_bytes = _collect_audio_bytes(audio_iter)

    if output_path is None:
        AUDIO_OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_path = AUDIO_OUTPUTS_DIR / f"music_{ts}.mp3"
    else:
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

    output_path.write_bytes(audio_bytes)
    return output_path


def list_voices(api_key: str, search: str = "") -> list[dict[str, str]]:
    """Search the ElevenLabs voice library. Returns list of {voice_id, name, preview_url, labels}."""
    from elevenlabs import ElevenLabs

    client = ElevenLabs(api_key=api_key)
    if search:
        response = client.voices.search(search=search, page_size=20)
        voices_list = response.voices if hasattr(response, "voices") else []
    else:
        response = client.voices.get_all()
        voices_list = response.voices if hasattr(response, "voices") else []

    results: list[dict[str, str]] = []
    for v in voices_list[:50]:
        labels = ""
        if hasattr(v, "labels") and v.labels:
            if isinstance(v.labels, dict):
                labels = ", ".join(f"{k}: {val}" for k, val in v.labels.items())
            else:
                labels = str(v.labels)
        results.append({
            "voice_id": getattr(v, "voice_id", ""),
            "name": getattr(v, "name", "Unknown"),
            "preview_url": getattr(v, "preview_url", "") or "",
            "labels": labels,
        })
    return results


# ---------------------------------------------------------------------------
# FFmpeg audio mixer
# ---------------------------------------------------------------------------

def _get_ffmpeg_exe() -> str:
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return "ffmpeg"


def _build_layer_filter(
    input_idx: int,
    settings: AudioLayerSettings,
    total_duration: float,
) -> str:
    """Build an FFmpeg filter chain string for one audio layer."""
    filters: list[str] = []

    vol = max(0.0, settings.volume_pct / 100.0)
    filters.append(f"volume={vol:.2f}")

    if settings.bass_db != 0:
        filters.append(f"lowshelf=frequency=300:gain={settings.bass_db:.1f}")
    if settings.mid_db != 0:
        filters.append(f"equalizer=frequency=1500:width_type=o:width=2:gain={settings.mid_db:.1f}")
    if settings.treble_db != 0:
        filters.append(f"highshelf=frequency=6000:gain={settings.treble_db:.1f}")

    if settings.pitch_semitones != 0:
        ratio = 2.0 ** (settings.pitch_semitones / 12.0)
        filters.append(f"asetrate=44100*{ratio:.4f},aresample=44100")

    if settings.reverb_amount > 0:
        delay_ms = int(60 + settings.reverb_decay * 200)
        decay = min(0.9, 0.2 + settings.reverb_amount * 0.6)
        filters.append(f"aecho=0.8:{settings.reverb_amount:.2f}:{delay_ms}:{decay:.2f}")

    if settings.pan != 0:
        if settings.pan < 0:
            l_vol = 1.0
            r_vol = max(0.0, 1.0 + settings.pan)
        else:
            l_vol = max(0.0, 1.0 - settings.pan)
            r_vol = 1.0
        filters.append(f"pan=stereo|c0={l_vol:.2f}*c0|c1={r_vol:.2f}*c1")

    if settings.fade_in_sec > 0:
        filters.append(f"afade=t=in:d={settings.fade_in_sec:.1f}")
    if settings.fade_out_sec > 0 and total_duration > 0:
        start = max(0, total_duration - settings.fade_out_sec)
        filters.append(f"afade=t=out:st={start:.1f}:d={settings.fade_out_sec:.1f}")

    label = f"[a{input_idx}]"
    chain = ",".join(filters) if filters else "anull"

    delay_filter = ""
    if settings.offset_sec > 0:
        delay_ms = int(settings.offset_sec * 1000)
        delay_filter = f"adelay={delay_ms}|{delay_ms},"

    return f"[{input_idx}:a]{delay_filter}{chain}{label}"


def get_audio_duration(file_path: str | Path) -> float:
    """Get duration of an audio/video file in seconds."""
    ffmpeg_exe = _get_ffmpeg_exe()
    probe_exe = ffmpeg_exe.replace("ffmpeg", "ffprobe") if "ffmpeg" in ffmpeg_exe else "ffprobe"
    cmd = [
        probe_exe, "-v", "error",
        "-show_entries", "format=duration",
        "-of", "csv=p=0",
        str(file_path),
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        return float(result.stdout.strip())
    except Exception:
        return 0.0


def mix_audio_layers(
    layer_paths: list[Path],
    layer_settings: list[AudioLayerSettings],
    mixer_settings: MixerSettings,
    output_path: Path,
    target_duration: float = 0.0,
) -> Path:
    """Mix multiple audio layers with per-layer and master effects via FFmpeg."""
    ffmpeg_exe = _get_ffmpeg_exe()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if not layer_paths:
        raise ValueError("No audio layers to mix.")

    if target_duration <= 0:
        target_duration = max(get_audio_duration(p) for p in layer_paths)

    inputs: list[str] = []
    for p in layer_paths:
        inputs.extend(["-i", str(p)])

    filter_parts: list[str] = []
    mix_inputs: list[str] = []
    for idx, (path, settings) in enumerate(zip(layer_paths, layer_settings)):
        layer_filter = _build_layer_filter(idx, settings, target_duration)
        filter_parts.append(layer_filter)
        mix_inputs.append(f"[a{idx}]")

    if len(mix_inputs) > 1:
        mix_str = "".join(mix_inputs) + f"amix=inputs={len(mix_inputs)}:duration=longest:dropout_transition=2[mixed]"
        filter_parts.append(mix_str)
        final_label = "[mixed]"
    else:
        final_label = mix_inputs[0]

    master_filters: list[str] = []
    master_vol = max(0.0, mixer_settings.master_volume_pct / 100.0)
    master_filters.append(f"volume={master_vol:.2f}")
    if mixer_settings.compress:
        master_filters.append(
            f"acompressor=threshold={mixer_settings.compress_threshold_db:.1f}dB"
            f":ratio={mixer_settings.compress_ratio:.1f}:attack=5:release=50"
        )
    if mixer_settings.normalize:
        master_filters.append("loudnorm=I=-16:TP=-1.5:LRA=11")

    master_chain = ",".join(master_filters)
    filter_parts.append(f"{final_label}{master_chain}[out]")

    filter_complex = ";".join(filter_parts)

    cmd = [
        ffmpeg_exe, "-y",
        *inputs,
        "-filter_complex", filter_complex,
        "-map", "[out]",
        "-c:a", "libmp3lame", "-b:a", "192k",
        str(output_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if result.returncode != 0:
        raise RuntimeError(f"FFmpeg mix failed: {(result.stderr or '')[-500:]}")
    return output_path


def mux_audio_into_video(
    video_path: str | Path,
    audio_path: str | Path,
    output_path: str | Path,
) -> Path:
    """Combine a video (possibly silent) with an audio file into a new MP4."""
    ffmpeg_exe = _get_ffmpeg_exe()
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    cmd = [
        ffmpeg_exe, "-y",
        "-i", str(video_path),
        "-i", str(audio_path),
        "-c:v", "copy",
        "-c:a", "aac", "-b:a", "192k",
        "-map", "0:v:0", "-map", "1:a:0",
        "-shortest",
        str(output_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if result.returncode != 0:
        raise RuntimeError(f"FFmpeg mux failed: {(result.stderr or '')[-500:]}")
    return output_path


# ---------------------------------------------------------------------------
# Lip Sync — mouth-timing detection + timed TTS
# ---------------------------------------------------------------------------

@dataclass
class MouthSegment:
    """A time interval where the mouth appears open (character is 'speaking')."""
    start_sec: float
    end_sec: float
    duration_sec: float


def _merge_raw_segments(
    raw: list[MouthSegment], merge_gap_sec: float
) -> list[MouthSegment]:
    """Bridge small gaps between consecutive segments."""
    if not raw:
        return []
    merged: list[MouthSegment] = [raw[0]]
    for seg in raw[1:]:
        prev = merged[-1]
        if seg.start_sec - prev.end_sec <= merge_gap_sec:
            merged[-1] = MouthSegment(prev.start_sec, seg.end_sec, seg.end_sec - prev.start_sec)
        else:
            merged.append(seg)
    return merged


def _frame_bools_to_segments(
    flags: list[bool], fps: float, min_segment_sec: float
) -> list[MouthSegment]:
    """Convert per-frame bool list to MouthSegment list."""
    segs: list[MouthSegment] = []
    in_seg = False
    seg_start = 0.0
    for i, is_on in enumerate(flags):
        t = i / fps
        if is_on and not in_seg:
            seg_start = t
            in_seg = True
        elif not is_on and in_seg:
            dur = t - seg_start
            if dur >= min_segment_sec:
                segs.append(MouthSegment(seg_start, t, dur))
            in_seg = False
    if in_seg:
        final_t = len(flags) / fps
        dur = final_t - seg_start
        if dur >= min_segment_sec:
            segs.append(MouthSegment(seg_start, final_t, dur))
    return segs


def _detect_mouth_via_face_cascade(
    video_path: Path,
    dark_ratio_threshold: float,
) -> tuple[list[bool], float, int]:
    """Try Haar cascade face detection, return (per-frame open flags, fps, faces_found_count)."""
    import cv2
    import numpy as np

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"Cannot open video: {video_path}")

    fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
    face_cascade = cv2.CascadeClassifier(
        cv2.data.haarcascades + "haarcascade_frontalface_alt2.xml"
    )

    mouth_open_frames: list[bool] = []
    last_face_rect: tuple[int, int, int, int] | None = None
    faces_found_total = 0

    while True:
        ret, frame = cap.read()
        if not ret:
            break

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        h, w = gray.shape[:2]

        faces = face_cascade.detectMultiScale(
            gray, scaleFactor=1.15, minNeighbors=4,
            minSize=(max(30, w // 10), max(30, h // 10)),
        )

        face_rect = None
        if len(faces) > 0:
            areas = [fw * fh for (_, _, fw, fh) in faces]
            best = int(np.argmax(areas))
            fx, fy, fw, fh = faces[best]
            face_rect = (fx, fy, fw, fh)
            last_face_rect = face_rect
            faces_found_total += 1
        elif last_face_rect is not None:
            face_rect = last_face_rect

        is_open = False
        if face_rect is not None:
            fx, fy, fw, fh = face_rect
            mouth_top = fy + int(fh * 0.6)
            mouth_bottom = min(fy + fh, h)
            mouth_left = fx + int(fw * 0.2)
            mouth_right = fx + int(fw * 0.8)

            if mouth_bottom > mouth_top and mouth_right > mouth_left:
                mouth_roi = gray[mouth_top:mouth_bottom, mouth_left:mouth_right]
                if mouth_roi.size > 0:
                    threshold = int(np.mean(mouth_roi) * 0.55)
                    dark_pixels = np.sum(mouth_roi < threshold)
                    total_pixels = mouth_roi.size
                    dark_ratio = dark_pixels / total_pixels if total_pixels > 0 else 0
                    is_open = dark_ratio > dark_ratio_threshold

        mouth_open_frames.append(is_open)

    cap.release()
    return mouth_open_frames, fps, faces_found_total


def _detect_motion_based(
    video_path: Path,
    motion_threshold: float = 0.02,
) -> tuple[list[bool], float]:
    """Fallback: detect general frame-to-frame motion in the centre region.

    Useful for illustrated/stylized characters where Haar cascade face
    detection fails. Looks for brightness changes in the centre-lower
    portion of the frame (where a character's face/mouth usually is).
    """
    import cv2
    import numpy as np

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"Cannot open video: {video_path}")

    fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
    motion_flags: list[bool] = []
    prev_roi = None

    while True:
        ret, frame = cap.read()
        if not ret:
            break

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        h, w = gray.shape[:2]

        cy, cx = h // 2, w // 2
        roi_h, roi_w = max(h // 4, 40), max(w // 4, 40)
        y1 = max(0, cy - roi_h // 4)
        y2 = min(h, cy + roi_h)
        x1 = max(0, cx - roi_w // 2)
        x2 = min(w, cx + roi_w // 2)
        roi = gray[y1:y2, x1:x2].astype(np.float32)

        if prev_roi is not None and roi.shape == prev_roi.shape:
            diff = np.mean(np.abs(roi - prev_roi)) / 255.0
            motion_flags.append(diff > motion_threshold)
        else:
            motion_flags.append(False)

        prev_roi = roi

    cap.release()
    return motion_flags, fps


def detect_mouth_timing(
    video_path: str | Path,
    min_segment_sec: float = 0.3,
    merge_gap_sec: float = 0.25,
    dark_ratio_threshold: float = 0.12,
) -> list[MouthSegment]:
    """Detect when a character's mouth is open in a video.

    Primary strategy (Haar cascade face detection → mouth region analysis).
    Fallback strategy when no faces are found (common for illustrated characters):
      - Detects motion in the centre-lower region of the frame, which
        correlates with mouth/jaw movement even in drawn characters.

    Returns a list of MouthSegment with start/end times in seconds.
    """
    video_path = Path(video_path)

    mouth_flags, fps, faces_found = _detect_mouth_via_face_cascade(
        video_path, dark_ratio_threshold
    )

    if faces_found > 0 and any(mouth_flags):
        raw = _frame_bools_to_segments(mouth_flags, fps, min_segment_sec)
        return _merge_raw_segments(raw, merge_gap_sec)

    motion_flags, fps = _detect_motion_based(video_path)
    if motion_flags:
        raw = _frame_bools_to_segments(motion_flags, fps, min_segment_sec)
        return _merge_raw_segments(raw, merge_gap_sec)

    return []


def generate_lipsync_audio(
    elevenlabs_api_key: str,
    openai_api_key: str,
    video_path: str | Path,
    segments: list[MouthSegment],
    voice_id: str = "JBFqnCBsd6RMkjVDRZzb",
    model_id: str = "eleven_v3",
    original_prompt: str = "",
    metadata: dict[str, Any] | None = None,
    output_path: str | Path | None = None,
) -> Path:
    """Generate speech timed to mouth-open segments and compose into one audio file.

    Pipeline:
    1. GPT-4o writes dialogue lines — one per detected mouth segment —
       using the video's original prompt + segment timing as context.
    2. ElevenLabs TTS generates each line as a separate clip.
    3. FFmpeg places each clip at the correct timestamp with silence in between.
    """
    from openai import OpenAI

    video_path = Path(video_path)
    voice_id = (voice_id or "").strip() or DEFAULT_VOICE_ID
    if not segments:
        raise ValueError("No mouth-open segments detected — nothing to lip-sync.")

    segment_descriptions = []
    for i, seg in enumerate(segments):
        segment_descriptions.append(
            f"Segment {i+1}: {seg.start_sec:.1f}s – {seg.end_sec:.1f}s ({seg.duration_sec:.1f}s long)"
        )
    segments_text = "\n".join(segment_descriptions)

    meta_context = ""
    if metadata:
        meta_context = (
            f"\nOriginal animation prompt: {metadata.get('prompt', metadata.get('original_user_prompt', ''))}"
            f"\nAsset type: {metadata.get('asset_type', 'Postcard')}"
        )
    if original_prompt:
        meta_context += f"\nUser's prompt: {original_prompt}"

    client = OpenAI(api_key=openai_api_key)
    response = client.chat.completions.create(
        model="gpt-4o",
        messages=[
            {
                "role": "system",
                "content": (
                    "You are a dialogue writer for animated postcard characters. "
                    "Given timing segments where a character's mouth is open, write one short spoken line "
                    "per segment. Each line should be speakable in roughly the segment's duration. "
                    "Match the scene's mood and energy. Respond in JSON: a list of objects with "
                    '"segment" (int, 1-indexed) and "line" (string). Only return valid JSON, no fences.'
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Write dialogue for these mouth-open segments:{meta_context}\n\n{segments_text}\n\n"
                    "Keep each line short enough to speak in the given duration. "
                    "Energetic, fun, postcard-appropriate."
                ),
            },
        ],
        max_tokens=500,
        temperature=0.7,
    )

    raw = (response.choices[0].message.content or "").strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[-1].rsplit("```", 1)[0].strip()

    try:
        lines_data = json.loads(raw)
    except json.JSONDecodeError:
        lines_data = [{"segment": i + 1, "line": f"Hey there!"} for i in range(len(segments))]

    if isinstance(lines_data, dict) and "lines" in lines_data:
        lines_data = lines_data["lines"]

    from elevenlabs import ElevenLabs as ElevenLabsClient

    el_client = ElevenLabsClient(api_key=elevenlabs_api_key)

    clip_paths: list[tuple[float, Path]] = []
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp = Path(tmp_dir)
        for item in lines_data:
            seg_idx = int(item.get("segment", 1)) - 1
            line = str(item.get("line", "")).strip()
            if seg_idx < 0 or seg_idx >= len(segments) or not line:
                continue

            seg = segments[seg_idx]
            clip_file = tmp / f"clip_{seg_idx}.mp3"

            audio_iter = el_client.text_to_speech.convert(
                text=line,
                voice_id=voice_id,
                model_id=model_id,
                output_format="mp3_44100_128",
            )
            clip_file.write_bytes(_collect_audio_bytes(audio_iter))
            clip_paths.append((seg.start_sec, clip_file))

        if not clip_paths:
            raise RuntimeError("No speech clips were generated.")

        if output_path is None:
            AUDIO_OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_path = AUDIO_OUTPUTS_DIR / f"lipsync_{ts}.mp3"
        else:
            output_path = Path(output_path)
            output_path.parent.mkdir(parents=True, exist_ok=True)

        video_duration = get_audio_duration(video_path)
        if video_duration <= 0:
            video_duration = max(s.end_sec for s in segments) + 1.0

        _compose_timed_clips(clip_paths, video_duration, output_path)

    return output_path


def _compose_timed_clips(
    clips: list[tuple[float, Path]],
    total_duration: float,
    output_path: Path,
) -> None:
    """Place multiple audio clips at specific timestamps into one file using FFmpeg."""
    ffmpeg_exe = _get_ffmpeg_exe()

    inputs: list[str] = []
    filter_parts: list[str] = []

    inputs.extend(["-f", "lavfi", "-t", f"{total_duration:.2f}", "-i", "anullsrc=r=44100:cl=stereo"])

    for idx, (start_sec, clip_path) in enumerate(clips):
        input_idx = idx + 1
        inputs.extend(["-i", str(clip_path)])
        delay_ms = int(start_sec * 1000)
        filter_parts.append(f"[{input_idx}:a]adelay={delay_ms}|{delay_ms}[d{idx}]")

    overlay = "[0:a]"
    for idx in range(len(clips)):
        next_label = f"[m{idx}]" if idx < len(clips) - 1 else "[out]"
        prev_label = overlay
        filter_parts.append(
            f"{prev_label}[d{idx}]amix=inputs=2:duration=first:dropout_transition=0{next_label}"
        )
        overlay = next_label

    filter_complex = ";".join(filter_parts)

    cmd = [
        ffmpeg_exe, "-y",
        *inputs,
        "-filter_complex", filter_complex,
        "-map", "[out]",
        "-c:a", "libmp3lame", "-b:a", "192k",
        "-t", f"{total_duration:.2f}",
        str(output_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if result.returncode != 0:
        raise RuntimeError(f"FFmpeg timed-clip compose failed: {(result.stderr or '')[-500:]}")
