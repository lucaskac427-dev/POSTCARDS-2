# API Contract

## Compatibility constraints

- Metadata JSON envelopes across `Designs/*`, `Animations/*`, `Live Products/*`, `AR OUTPUTS/vizualizer-ar/manifest.json`, `outputs/` + `outputs_video/` (legacy) — all use the same `save_generation_metadata()` serialization (handles `bytes` → base64, `Path` → string, pydantic models → dict).
- Path shape: versioned folder names (`{base}`, `{base}_v2`, ...) are expected by `load_recent_generation_history()`.
- `load_recent_image_records()` return shape must keep every key the UI reads (see bottom of this file).
- `custom_templates.json`: `{ "design_templates": [...], "style_templates": [...] }` each with `name` / `text` / `updated_at`.
- Final TIFF specs:
  - Postcard front: **1410×1875 @ 300 DPI, RGB, LZW**.
  - Postcard back: **1500×1950 @ 300 DPI, RGB, LZW**.
  - Sticker: 1200×1500 @ 300 DPI (artboard; die-cut min/max enforced).
  - Screen print: 4200×4500 @ 300 DPI.
- AR gallery manifest envelope: `{"title": str, "experiences": [ ... ]}` — `load_gallery_manifest()` returns only the experiences list but also accepts a bare-list legacy file.
- `DEFAULT_OVERLAY_TRANSFORM` = `{scale_x:1.0, scale_y:1.0, offset_x:0.0, offset_y:0.0, offset_z:0.0, rotation_z:0.0}`. Entries that match defaults omit the `overlay_transform` key in manifest.

---

## Image generation

### Generate source image
- `client.images.generate()`
- `model="gpt-image-1.5"`, `size="1024x1536"`, `output_format="png"`, `quality="high"`.
- Response: `ImagesResponse` with `data[0].b64_json`.
- Wrapped in `call_openai_with_retry()` (up to 4 attempts, exponential backoff on rate limits).

### Generate transparent subject / slogan graphic
- Same call + `background="transparent"`. Slogan uses `size="1536x1024"`.

### Edit source image
- `client.images.edit(model, image, prompt, size="1024x1536", output_format="png", quality="high")`.
- Variation strength / edit instruction assembled by `build_variation_prompt()` / `build_edit_prompt()`.
- TIFF/AI/PDF base images are converted to a temporary PNG before upload.

### Edit source image with mask
- Same as edit + `mask=<file>`. Tries `size="auto"` first, falls back to `"1024x1536"`.
- Used by the front-slogan in-paint pipeline (`plan_front_slogan_edit` → `create_front_slogan_edit_mask`).

---

## Video generation

### OpenAI Sora

**Create job**
- `client.videos.create(model, prompt, input_reference, seconds, size, timeout=300)`
- `model`: `"sora-2"` (also `"sora-2-pro"` historical label).
- `seconds`: 4 | 8 | 12 | 16 | 20 (subject to per-model duration map).
- `size`: `"1280x720"` (720p) or `"1792x1024"` (1080p).
- Response: `{id, status:"created"}`.

**Poll**
- `client.videos.retrieve(video_id)` every 5s.
- Terminal statuses: `completed`, `succeeded`, `failed`, `cancelled`, `expired`. Timeout 30 min.

**Download**
- `client.videos.download_content(video_id, variant="video").write_to_file(path)` — MP4.
- `client.videos.download_content(video_id, variant="thumbnail").write_to_file(path)` — PNG (falls back to stage reference on failure).

**Follow-up (remix / edit / extend)**
- `client.videos.create(..., input_video=<video_id>, ...)`. Only Sora videos with a saved `video_id` can be remixed; uploaded MP4 editing is not enabled.

### Google Veo

**Generate**
- `genai_client.models.generate_videos(model, prompt, image, config)`.
- `model`: `"veo-3.1-generate-preview"` (also `"veo-3.0-generate-001"` historical).
- `config=types.GenerateVideosConfig(person_generation="allow_all", aspect_ratio="16:9")`.
- Returns operation. Poll `operation.done` (wrapped in `call_veo_with_retry` for capacity errors). Timeout 15 min.
- Completed result has `result.generated_videos[0].video.uri` (downloaded as bytes).

**Extend**
- Same call with `video=<previous_video_reference>`. Extends by 8s. Veo 3.1 only.

### Kling 2.6 Pro

**Auth** — HS256 JWT generated via PyJWT from `KLING_ACCESS_KEY` + `KLING_SECRET_KEY`:
```python
jwt.encode({"iss": KLING_ACCESS_KEY, "exp": now + 1800, "nbf": now - 5}, KLING_SECRET_KEY, algorithm="HS256")
```

**Generate** — `run_kling_video_generation()` in `app.py`:
- `POST` Kling image-to-video endpoint with `Authorization: Bearer <jwt>`, JSON body including model, prompt, image reference, duration.
- Response: task id.

**Poll** — `_poll_kling_video(task_id, jwt)`:
- `GET` task status endpoint every ~5s.
- On success: download MP4 from returned URL.

### xAI Grok Video

**Generate**
- `POST https://api.x.ai/v1/videos/generations`
- Headers: `Authorization: Bearer $XAI_API_KEY`, `Content-Type: application/json`.
- Body:
  ```json
  {
    "model": "grok-imagine-video",
    "prompt": "...",
    "image": {"url": "data:image/png;base64,..."},
    "duration": 5,
    "aspect_ratio": "16:9",
    "resolution": "720p"
  }
  ```
- Response: `{"request_id": "..."}`.

**Poll**
- `GET https://api.x.ai/v1/videos/{request_id}` every 5s.
- Response: `{"status": "pending"|"done"|"failed"|"expired", "video": {"url": "...", "duration": N}, "model": "grok-imagine-video"}`. Download URL is ephemeral.

**Extend**
- `POST https://api.x.ai/v1/videos/extensions` with `{model, prompt, duration:2-10, video:{url}}`.

### Seedance 2.0 (ByteDance via fal)

- `run_seedance_video_generation()` sets `os.environ["FAL_KEY"] = FAL_KEY`.
- Calls `fal_client.run("bytedance/seedance-2.0/image-to-video", arguments={prompt, image_url, duration, ...})`.
- Response dict includes video URL → downloaded to local MP4.
- Prompt built by `_build_seedance_ar_video_prompt()` in `video_pipeline.py` (Seedance-specific shaping).

### Post-processing

**`stabilize_ar_video(input_path, output_path, marker_image, ...)`**
- OpenCV `matchTemplate` per frame → affine transform → re-encode via FFmpeg x264. Used to keep the postcard locked when camera motion drifts.

**`export_transparent_webm(input_path, chroma_hex, output_path, similarity=0.30, blend=0.18, bitrate="2M")`**
- FFmpeg `chromakey` + VP9 `yuva420p` with audio preserved (`preserve_audio=True`).

**`export_transparent_webm_hq(...)`** (OpenCV + numpy per-frame keying + imageio → FFmpeg VP9 yuva420p).

---

## Audio

### OpenAI transcription
- `client.audio.transcriptions.create(model="gpt-4o-mini-transcribe", file=<audio>)` → `.text` string.
- Up to 3 attempts, 600s timeout.

### Director Prompt Builder (video workspace)
- Primary: OpenAI `gpt-4o-mini-transcribe` chunked at 30s for long audio (up to 6 attempts, 250 MB max).
- Alternative: Google Gemini `gemini-3-flash-preview` for audio.
- Fallback: local `faster-whisper` `base` model.
- Rewrite: `gpt-4o-mini` chat/responses → polished animation prompt.

### Audio workspace director
- `analyze_video_for_audio(api_key, video_path, ...)` — GPT-4o sees sampled frames and returns JSON `{scene_description, sfx_description, dialogue_guess, music_mood, has_audio}`.

### ElevenLabs
- TTS: `client.text_to_speech.convert(voice_id, model_id, text)` with default `eleven_v3`. Supported: `eleven_v3`, `eleven_multilingual_v2`, `eleven_flash_v2_5`, `eleven_turbo_v2_5`.
- SFX: `client.text_to_sound_effects.convert(text=..., model_id="eleven_text_to_sound_v2")`.
- Music: `client.music.compose(prompt=..., duration_seconds=..., model_id=...)`.
- Voices: `client.voices.search()` / `get_all()`.
- Default voice id: `JBFqnCBsd6RMkjVDRZzb`.

### Lipsync
- `detect_mouth_timing(video_path, ...)` — OpenCV Haar cascade + motion-diff fallback → list of `MouthSegment(start_sec, end_sec, duration_sec)`.
- `generate_lipsync_audio(api_key, video_path, segments, voice_id, ...)` — GPT-4o writes per-segment lines → per-segment ElevenLabs TTS → FFmpeg `adelay` mix.

### Mixer
- `mix_audio_layers(layers: list[tuple[path, AudioLayerSettings]], master: MixerSettings, output_path)` — per-layer volume / EQ / reverb / pitch / pan / fades; master normalize + optional compressor via FFmpeg filter graph.
- `mux_audio_into_video(video_path, audio_path, output_path)` — FFmpeg re-mux, copy video stream.

---

## AR publishing (`eightwall_publish.py`)

### Constants
- `AR_OUTPUTS_DIR = PROJECT_ROOT / "AR OUTPUTS"`
- `GALLERY_SLUG = "vizualizer-ar"`, `GALLERY_PROJECT_NAME = "vizualizer-ar"`
- `GALLERY_DIR = AR_OUTPUTS_DIR / GALLERY_SLUG`
- `GALLERY_EXPERIENCES_SUBDIR = "experiences"`
- `GALLERY_MANIFEST_FILENAME = "manifest.json"`
- `GALLERY_TITLE_DEFAULT = "Vizualizer"`
- `INDEX_FILENAME = "index.html"`
- `OVERLAY_MP4_FILENAME = "overlay.mp4"` (alias `OVERLAY_FILENAME`)
- `OVERLAY_LEGACY_WEBM_FILENAME = "overlay.webm"`
- `IMAGE_TARGETS_SUBDIR = "image-targets"`
- `QR_FILENAME = "qr.png"`
- `METADATA_FILENAME = "ar_metadata.json"`
- `FINALIZED_FRONT_WIDTH_PX=1410`, `FINALIZED_FRONT_HEIGHT_PX=1875`, `FINALIZED_BACK_WIDTH_PX=1500`, `FINALIZED_BACK_HEIGHT_PX=1950`, `FINALIZED_TARGET_DPI=300`.
- `LIVE_PRODUCTS_ROOT = PROJECT_ROOT / "Live Products"`
- `LIVE_POSTCARD_SEA_LIFE_ROOT = LIVE_PRODUCTS_ROOT / "Postcard Sea Life Line"`
- `FINALIZED_PAIRS_DIR = LIVE_POSTCARD_SEA_LIFE_ROOT`
- Finalized pair filenames: `LIVE_FRONT_FILENAME="front.png"`, `LIVE_ANIMATION_FILENAME="animation.mp4"`, `LIVE_ANIMATION_WEBM_FILENAME="animation.webm"`, `LIVE_SLOGAN_FILENAME="slogan.png"`, `LIVE_BACK_FILENAME="back.png"`, `LIVE_QR_FILENAME="qr.png"`, `FINALIZED_FRONT_FILENAME="finalized_front.tiff"`, `FINALIZED_BACK_FILENAME="finalized_back.tiff"`, `FINALIZED_METADATA_FILENAME="metadata.json"`.
- `NODE_WRAPPER_PATH = PROJECT_ROOT / "tools" / "ar" / "generate_image_target.mjs"`
- `TEMPLATE_PATH = PROJECT_ROOT / "templates" / "ar" / "image_target_page.html"`
- `GALLERY_TEMPLATE_PATH = PROJECT_ROOT / "templates" / "ar" / "gallery_page.html"`
- `NODE_MODULES_DIR = PROJECT_ROOT / "node_modules"`
- `_ALPHA_PIX_FMTS` — frozenset of all `yuva*`, `rgba`, `argb`, `ya*`, `pal8` pixel formats.

### Exception + dataclass
- `ARPublishError(RuntimeError)`.
- `ARExperience(slug, title, experience_dir, index_html_path, overlay_path, marker_dir, target_json_path, metadata={}, qr_png_path=None, public_url=None)`.

### Public functions

**Image-target + legacy single page**
- `slugify(raw, fallback="ar-experience")` — URL/fs-safe; leading digit prefixed `ar-`; max 48.
- `experience_dir_for(slug)` / `unique_experience_dir(base_slug)`.
- `process_image_target(source_image, slug, out_dir, overwrite=True)` — runs `node generate_image_target.mjs`; returns parsed JSON dict with `targetJsonPath`, `name`, `type`, `resources`, `imagePath`.
- `build_ar_page(slug, title, target_data, overlay_aspect=(1.0,1.3), overlay_relpath="overlay.mp4", chroma_hex=None, chroma_similarity=0.28, chroma_smoothness=0.14, chroma_spill=0.80)` — single-experience HTML.
- `stage_ar_experience(source_image, overlay_webm, slug, title, overlay_aspect=None, extra_metadata=None)` — legacy per-experience folder under `AR_OUTPUTS_DIR/<slug>/`.

**Video introspection / chroma**
- `video_has_audio_stream(path)`, `video_has_alpha(path)`, `probe_video_pix_fmt(path)`, `probe_video_aspect(path)`, `probe_image_aspect(path)`.
- `detect_chroma_backdrop_hex(source_video, sample_time_sec=0.0)` — corner-sample dominant saturated hex.
- `export_alpha_webm_ffmpeg(source_video, chroma_hex, output_path, similarity=0.30, blend=0.18, bitrate="2M", crf=20, preserve_audio=True, audio_bitrate="128k")`.

**Gallery**
- `gallery_experiences_dir()`, `gallery_manifest_path()`, `gallery_index_html_path()`, `gallery_qr_path()`.
- `load_gallery_manifest()` → `list[dict]` (only the `experiences` array).
- `save_gallery_manifest(entries)` — writes `{"title":..., "experiences":[...]}`.
- `add_experience_to_gallery(source_image, overlay_video, slug, title, chroma_hex=None, chroma_similarity=..., chroma_smoothness=..., chroma_spill=..., overlay_transform=None, extra_metadata=None)` — image-target + copy overlay → manifest upsert → `rebuild_gallery_index()`.
- `remove_experience_from_gallery(slug)` — drops manifest entry + deletes `experiences/<slug>/`.
- `rebuild_gallery_index(title=None)` — writes `vizualizer-ar/index.html` from template + manifest (stripping `source_image` field from embedded JSON).

**Cloudflare deploy**
- `_resolve_wrangler_cmd(wrangler_bin=None)` → `node_modules/.bin/wrangler` if present else `"wrangler"`.
- `is_wrangler_authenticated(wrangler_bin=None)` — runs `wrangler whoami`.
- `_pages_project_exists(project_name, wrangler_cmd)` / `_create_pages_project(project_name, branch, wrangler_cmd)`.
- `deploy_gallery(cloudflare_project=None, wrangler_bin=None, branch="main")` — `wrangler pages deploy AR\ OUTPUTS/vizualizer-ar --project-name <name> --branch main --commit-dirty=true`; writes `.deploy_state.json`; returns URL.
- `load_gallery_deploy_state()` → `.deploy_state.json` dict.
- `resolve_public_base_url(project_name)` — `AR_PUBLIC_DOMAIN` env else `https://<project>.pages.dev`.
- `gallery_public_url()` — prefers env; else cached deploy state URL.

**QR**
- `generate_qr_image(url, box_size=14, border=2)` → PIL image.
- `generate_qr_png(url, out_path, box_size=14, border=2)` → write PNG.

**Finalized print pair**
- `finalized_pair_dir_for(slug)` → `FINALIZED_PAIRS_DIR / slugify(slug)`.
- `save_finalized_pair(slug, title, front_image, back_image, front_png=None, back_png=None, slogan_png=None, qr_png=None, animation_mp4=None, animation_webm=None, extra_metadata=None, target_dpi=300)` — writes TIFF pair + components + `metadata.json`.

### Manifest entry schema

```json
{
  "slug": "turtle-underwater",
  "title": "Turtle Underwater",
  "aspect_w": 1.0,
  "aspect_h": 1.3333,
  "overlay_relpath": "experiences/turtle-underwater/overlay.mp4",
  "target_data": { "name": "...", "type": "...", "imagePath": "experiences/.../image-targets/turtle-underwater.png", "resources": {...}, "properties": {...}, "metadata": {...} },
  "overlay_pix_fmt": "yuv420p",
  "overlay_has_alpha": false,
  "chroma_hex": "#00ff00",
  "chroma_similarity": 0.28,
  "chroma_smoothness": 0.14,
  "chroma_spill": 0.80,
  "overlay_transform": { "scale_x": 1.0, "scale_y": 1.0, "offset_x": 0.0, "offset_y": 0.0, "offset_z": 0.0, "rotation_z": 0.0 },
  "source_image": "/abs/path/to/marker.png",
  "extra": {}
}
```

Notes:
- `source_image` is stripped from the JSON embedded in `index.html` by `rebuild_gallery_index()`.
- `overlay_transform` is omitted entirely when all values equal `DEFAULT_OVERLAY_TRANSFORM`.

---

## AR runtime templates

### `templates/ar/gallery_page.html`

- Tokens (naive `{{name}}` replacement): `{{gallery_title}}`, `{{gallery_title_json}}`, `{{experiences_json}}`, `{{is_empty_json}}`.
- Loads A-Frame 1.5.0 + `@8thwall/xrextras@1` + `@8thwall/engine-binary@1` (data-preload-chunks="slam") via CDN.
- Registers `AFRAME.registerShader('chromakey-video', {fragmentShader, uniforms:{src, chromaColor, similarity, smoothness, spill}})`.
- Per experience: creates `<xrextras-named-image-target name="<slug>">` with a plane whose:
  - `geometry.width = (aspect_w || 1) * scaleX`
  - `geometry.height = (aspect_h || 1) * scaleY`
  - `position = "offX offY*aspect_h offZ"`
  - `rotation = "0 0 rotZ"`
  - material is the chromakey shader when `exp.chroma_hex` truthy; otherwise `shader:flat; alphaTest:0.01` (legacy alpha WebM fallback).

### `templates/ar/image_target_page.html`

- Tokens: `{{title}}`, `{{target_name}}`, `{{target_json}}`, `{{overlay_aspect_w}}`, `{{overlay_aspect_h}}`, `{{overlay_relpath_json}}`, `{{chroma_hex_json}}`, `{{chroma_similarity_json}}`, `{{chroma_smoothness_json}}`, `{{chroma_spill_json}}`.
- Single-target `<xrextras-named-image-target>`; plane fixed at `position="0 0 0"` `rotation="0 0 0"` (no transform).
- Used for legacy per-postcard bundles.

---

## `viz_ar_plane_editor` Streamlit component

**Declaration** (in `app.py`):
```python
import streamlit.components.v1 as components
_AR_PLANE_EDITOR_DIR = Path("assets/ar_plane_editor").resolve()
_ar_plane_editor = components.declare_component("viz_ar_plane_editor", path=str(_AR_PLANE_EDITOR_DIR))

def ar_plane_editor(*, postcard, overlay, video, chromaHex, chromaSimilarity=0.28,
                    chromaSmoothness=0.14, chromaSpill=0.80, aspectH, transform,
                    height=640, key=None):
    return _ar_plane_editor(
        postcard=postcard, overlay=overlay, video=video,
        chromaHex=chromaHex, chromaSimilarity=chromaSimilarity,
        chromaSmoothness=chromaSmoothness, chromaSpill=chromaSpill,
        aspectH=aspectH, transform=transform, height=height,
        default=None, key=key,
    )
```

**Inbound args** (object destructured from `event.data.args`):

| Key | Type | Purpose |
|-----|------|---------|
| `postcard` | data URL | Marker texture (edit mode base material) |
| `overlay` | data URL | Static keyed PNG fallback (edit mode overlay) |
| `video` | data URL | MP4 used in preview mode (shader texture source) |
| `chromaHex` | `"#rrggbb"` | Shader key color |
| `chromaSimilarity` | float (default 0.28) | Shader uniform — key-ball radius in BT.709 (Cb,Cr) |
| `chromaSmoothness` | float (default 0.14) | Shader uniform — width of the spill-suppression fade band |
| `chromaSpill` | float (default 0.80) | Shader uniform — strength of luma desaturation on fringe pixels |
| `aspectH` | float | Marker plane aspect (height when width = 1.0) |
| `transform` | dict | `{scale_x, scale_y, offset_x, offset_y, offset_z, rotation_z}` |
| `height` | int px | Iframe height (`Streamlit.setFrameHeight`) |

**Outbound** (`Streamlit.setComponentValue(payload)`):

| Key | Type | Notes |
|-----|------|-------|
| `scale_x`, `scale_y` | float | fixed-decimal |
| `offset_x`, `offset_y`, `offset_z` | float | fixed-decimal |
| `rotation_z` | float | radians |
| `_rev` | int | monotonically increasing to trigger rerun |
| `_action` | string | `"transform"` \| `"autofit"` \| `"reset"` |

**Behavioral contract**:
- The gizmo sends exactly one `_action="transform"` payload on `TransformControls` mouseUp.
- Auto-fit button sends `_action="autofit"`.
- Reset button (while targeting video overlay) sends `_action="reset"`.
- The app must rely on the component's own rerun (one per `setComponentValue`). **Do not** call `st.rerun()` again for transform events (causes the iframe reload / lag).

---

## Cloudflare Pages (`wrangler`)

- Binary resolution: `node_modules/.bin/wrangler` → fallback to `wrangler` on PATH.
- CWD for all subprocesses: project root.
- Commands used:
  - `wrangler whoami`
  - `wrangler pages project list`
  - `wrangler pages project create <name> --production-branch <branch>`
  - `wrangler pages deploy <folder> --project-name <name> --branch <branch> --commit-dirty=true`
- Env vars:
  - `CLOUDFLARE_API_TOKEN` — required for non-interactive auth.
  - `CLOUDFLARE_ACCOUNT_ID` — required if the token has access to multiple accounts.
  - `AR_PUBLIC_DOMAIN` — overrides `https://<project>.pages.dev` as the public base URL.

---

## Internal pipeline functions

### `process_postcard_image(source_path, output_path, crop_box=None)` → `ProcessedArtworkResult`
- Writes TIFF at 1410×1875, 300 DPI, RGB, LZW.

### `process_sticker_image(source_path, output_path, crop_box=None, die_cut_shape=None)` → `ProcessedArtworkResult`
- Writes 1200×1500 @ 300 DPI; applies `apply_sticker_die_cut_mask` when a shape is provided.

### `validate_output_image(output_path)` → `OutputValidation`
- Fields: `output_path`, `width_px`, `height_px`, `dpi_x`, `dpi_y`, `image_format`, `mode`, `compression`, `width_inches`, `height_inches`, `expected_*`, `is_valid`.

### `save_generation_metadata(metadata_path, payload)`
- Writes JSON with `_make_json_serializable` (handles bytes → base64, `Path` → string, pydantic models → dict).

### `background_tasks.start_video_generation(session_id, target_fn, kwargs, extra_steps=None)`
- Starts a daemon thread that calls `target_fn(**kwargs, progress_callback=update_task_progress)`; supports sequential post-steps `[{"fn", "label"}, ...]`; auto-cancels after `_MAX_VIDEO_TASK_SECONDS` (50 min).

---

## Metadata JSON shapes

### Image generation
```json
{
  "timestamp": "20260408-235033",
  "design_surface": "front_artwork",
  "generation_mode": "new | create_variations | edit_existing",
  "product_type": "Postcard | Sticker | Screen print",
  "generation_folder_name": "bigfoot_margarita",
  "generation_folder_path": "/abs/path/...",
  "file_base": "bigfoot_margarita",
  "batch_count": 1,
  "original_user_prompt": "...",
  "display_prompt_summary": "...",
  "composed_prompt": "...",
  "selected_style_preset": "1940s Americana pin-up",
  "selected_style_category": "Modern Souvenir Poster",
  "selected_style_description": "...",
  "selected_template_name": "...",
  "selected_template_source": "built_in | custom",
  "selected_custom_style_template": "...",
  "output_paths": ["..."],
  "output_filenames": ["..."],
  "source_image_paths": ["..."],
  "source_image_filenames": ["..."],
  "contained_files": ["..."],
  "crop_settings": { "v1": { "mode": "auto", "horizontal_offset_pct": 0, "vertical_offset_pct": 0, "zoom_factor": 1.0, "crop_box": [l, t, r, b] } },
  "variation_instructions": "...",
  "edit_instructions": "...",
  "change_strength": "light changes | medium changes | major changes",
  "base_image_path": "...",
  "reference_asset_paths": ["..."],
  "reference_asset_filenames": ["..."]
}
```

### Video generation
```json
{
  "timestamp": "20260411_200141",
  "design_surface": "video_animation",
  "generation_mode": "video_ar_animation",
  "product_type": "Postcard | Sticker | Screen print",
  "generation_folder_name": "...",
  "generation_folder_path": "...",
  "file_base": "...",
  "model_label": "Sora 2 | Veo 3.1 | Kling 2.6 Pro | Grok Video | Seedance 2.0",
  "provider": "openai | google | kling | xai | fal",
  "api_model": "sora-2 | veo-3.1-generate-preview | kling-v2-6-pro | grok-imagine-video | bytedance/seedance-2.0/image-to-video",
  "video_id": "...",
  "video_status": "completed",
  "duration_seconds": 8,
  "motion_intensity": "Medium",
  "camera_motion": "None",
  "resolution_label": "1080p",
  "output_size": "1792x1024",
  "chroma_key_name": "Green",
  "chroma_key_hex": "#00ff00",
  "loop_mode": false,
  "ar_safe_framing": true,
  "asset_type": "Postcard | Sticker | Screen print",
  "intense_ar_animation": false,
  "interactive_breakout": false,
  "prompt": "...",
  "selected_source": { "postcard_code": "P2", "title": "..." },
  "stage_reference_path": "...",
  "output_paths": ["..."],
  "thumbnail_path": "...",
  "metadata_path": "...",
  "contained_files": ["..."]
}
```

### Finalized pair (`Live Products/.../metadata.json`)
```json
{
  "slug": "turtle-underwater",
  "title": "Turtle Underwater",
  "timestamp": "20260418-211346",
  "inputs": {
    "front_image_path": "...",
    "back_image_path": "...",
    "animation_mp4_path": "...",
    "animation_webm_path": "...",
    "slogan_png_path": "...",
    "qr_png_path": "..."
  },
  "outputs": {
    "finalized_front_tiff": "finalized_front.tiff",
    "finalized_back_tiff": "finalized_back.tiff",
    "front_png": "front.png",
    "back_png": "back.png",
    "slogan_png": "slogan.png",
    "qr_png": "qr.png",
    "animation_mp4": "animation.mp4",
    "animation_webm": "animation.webm"
  },
  "front_size_px": [1410, 1875],
  "back_size_px": [1500, 1950],
  "dpi": 300,
  "extra": {}
}
```

### AR experience legacy metadata (`ar_metadata.json`)
```json
{
  "slug": "...",
  "title": "...",
  "overlay_aspect": [1.0, 1.3333],
  "overlay_pix_fmt": "yuva420p",
  "overlay_has_alpha": true,
  "target_json_path": "image-targets/<slug>.json",
  "public_url": "https://<slug>.pages.dev",
  "created_at": "...",
  "extra": { ... }
}
```

---

## `load_recent_image_records(output_dir, history_limit, image_limit, design_surface)`

Returns a list of dicts with these keys (all must remain present for the UI):
- `id`, `label`, `image_kind` (`"source" | "final"`), `image_path`, `filename`
- `generation_folder_name`, `generation_folder_path`, `timestamp`, `prompt_summary`
- `file_base`, `generation_mode`, `metadata_path`
- `original_user_prompt`, `display_prompt_summary`
- `selected_style_preset`, `selected_style_category`, `selected_template_name`, `selected_custom_style_template`
- `product_type` (Postcard/Sticker/Screen print surfaces)
