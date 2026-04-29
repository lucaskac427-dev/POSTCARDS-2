# Architecture

## Shell / routing

`main()` → `set_page_config` → `ensure_storage()` → `initialize_session_state()` → `inject_app_styles()` → `_main_body()` → `render_app_footer()` (always).

`_main_body()` flow:
1. Load templates, recent image records, generation history, gallery items.
2. Normalize selections (template, style preset, style category).
3. Load env vars (`OPENAI_API_KEY`, `GEMINI_API_KEY`, `XAI_API_KEY`, `KLING_*`, `FAL_KEY`, `ELEVENLABS_API_KEY`).
4. `render_app_header()` — top bar; URL query params control state: `mode`, `ws`, `pt`, `calm`, `library`, `page`.
5. Special-case branches:
   - `?library=1` → open `_render_library_dialog()` (gallery list + remove + finalized previews).
   - `?page=brand-lab` → `render_brand_lab()` and return.
   - `media_mode == "Video"` → `render_video_workspace()` and return.
   - `media_mode == "Audio"` → `render_audio_workspace()` and return.
   - `workspace_page == AR_WORKSPACE` → `render_ar_setup_page()` full-width and return.
6. Default Image path: three-column layout (left rail + center + right library), branching on `workspace_page`.

## Major flows

### 1. New image (postcard / sticker / screen print)
1. User picks product type (top bar) → `_session_product_type()` routes to `primary_image_output_dir`.
2. User picks prompt preset or types; picks style category → style preset → optional design template → optional custom style template.
3. `build_generation_prompt()` / `build_sticker_redesign_prompt()` / `build_screen_print_conversion_prompt()` assemble the final prompt.
4. `build_generation_paths()` creates a versioned folder (`{base}`, `{base}_v2`, …) under the product root.
5. `generate_source_image()` calls `client.images.generate(model="gpt-image-1.5", size="1024x1536", quality="high", output_format="png")`.
6. `process_postcard_image()` or `process_sticker_image()` opens PNG → crop (center or manual offset/zoom) → Lanczos resize → save TIFF at the product's canonical resolution (Postcard 1410×1875, Sticker 1200×1500, Screen print 4200×4500) with 300 DPI + LZW.
7. `validate_output_image()` re-reads TIFF and asserts dimensions, DPI, mode, compression.
8. `save_generation_metadata()` writes metadata JSON.

### 2. Variation / Edit
1. User selects a record from `load_recent_image_records()`.
2. `build_variation_prompt()` (+ strength) or `build_edit_prompt()` assembles instruction.
3. `edit_source_image()` → `client.images.edit()` with the base image (TIFF/AI/PDF converted to temporary PNG).
4. Same `process_*_image` → validate → metadata.

### 3. Postcard back + slogan + QR
1. Pick a finished front (or final postcard from design library).
2. Auto-extract 3 dominant colors via `extract_primary_colors_from_design()`.
3. Generate slogan graphic via OpenAI (transparent PNG) using `build_slogan_graphic_prompt()`; optional in-paint mode uses `plan_front_slogan_edit` + `create_front_slogan_edit_mask` + `client.images.edit(..., mask=...)`.
4. `transform_slogan_art()` → `compose_slogan_on_front()` places on front.
5. `render_postcard_back_with_slogan_art()` → 1500×1950 back with border, divider, address lines, postmark, serial, slogan.
6. `render_qr_integrated_front()` loads `assets/qr_templates/scan_watch_template.psd`, recolors 3 zones from palette, scores 9 dead-space zones, places badge + QR.

### 4. AR setup (Apr 18–19 two-step layout)
Full-width in `render_ar_setup_page(...)`. No side panels.

**Step 1 — Finalize design**
- Left column: postcard picker, slogan text area, **💬 Slogan Idea Generator** expander (GPT-4o vision, 6 mixed-tone candidates in a 2×3 grid, each with a "Use this slogan →" button that pushes through `apply_pending_field_update("ar_finalize_slogan")`), location/serial inputs, include-QR toggle, QR placement + bottom text.
- Middle column: live previews — Front (slogan + QR baked in) and Back (slogan baked in). Buttons: regenerate slogan; shows AI slogan status.
- Right column: slogan placement sliders (scale, offset x/y, rotation) for front + back independently; QR position sliders (badge size, QR inside badge, nudge x/y); print dimensions.

**Step 2 — AR setup** (Apr 20 layout — full-bleed editor)
- Top strip (2 cols `[2, 1]`):
  - Left: overlay video picker (from `Animations/Postcards/…` or upload), experience title, slug preview, Cloudflare deploy toggle, `is_wrangler_authenticated()` status.
  - Right: chroma hex override + keyed status chip.
- Middle row (full container width — no column wrapper): `ar_plane_editor` 3D Three.js canvas at `height=760`. Gizmo-based scale/offset/rotation; floating MyWebAR-style chroma panel (top-right of canvas) with Key Color picker + presets, Similarity / Smoothness / Spill sliders, **▶ Play animation / ■ Stop animation** button, Reset button. Auto-fit / Reset / Preview buttons in toolbar. Preview opens a phone chassis in a procedural room with a "Start AR" landing screen and mute toggle.
- Bottom strip (2 cols `[2, 1]`):
  - Left: "What ships" summary card.
  - Right: Publish button (primary, stretch).

**Publish flow**:
1. `save_finalized_pair()` writes `finalized_front.tiff` + `finalized_back.tiff` + component PNGs/MP4 to `Live Products/Postcard Sea Life Line/<slug>/`.
2. `add_experience_to_gallery(source_image, overlay, slug, title, ...)` → runs Node `generate_image_target.mjs` → copies overlay into `AR OUTPUTS/vizualizer-ar/experiences/<slug>/overlay.mp4` → upserts manifest entry with chroma + transform.  Transform scales come from `_ar_canvas_fit_transform()` (full 1280×720 fits the camera frame, no crop).
3. `rebuild_gallery_index()` regenerates `vizualizer-ar/index.html` from `templates/ar/gallery_page.html` and applies `_migrate_legacy_entry()` to every existing manifest entry — strips `uv_crop`, refreshes stale `overlay_transform` scales.
4. `deploy_gallery()` runs `wrangler pages deploy AR OUTPUTS/vizualizer-ar --project-name vizualizer-ar --branch main` (creates project if missing); writes `.deploy_state.json` with `public_url`.
5. `gallery_qr_path()` / `generate_qr_png()` generates the gallery QR image.

**MP4 archive mirror**: independently of AR publish, every video provider's success path calls `_mirror_animation_to_mp4s_folder()` (`app.py`) → `utils.mirror_animation_mp4_to_flat_archive()`, which copies the `*_animation.mp4` into the flat `MP4s/` directory at the repo root.  The archive is best-effort (failures log a caption) and lives alongside the canonical `Animations/<Product>/<slug>/` tree, never instead of it.

### 5. Video AR animation
1. Pick source (front artwork or sticker upload).
2. `create_ar_stage_reference()` / `create_sticker_ar_stage_reference()` builds a 1792×1024 stage with chroma sides (or `CHROMA_KEY_OPTIONS` color).
3. `build_ar_video_prompt()` (routes to `_build_seedance_ar_video_prompt` when provider=fal) assembles the prompt with motion / camera / loop / AR-safe / intense controls.
4. Run provider:
   - **Sora**: `run_openai_video_generation()` — `client.videos.create(model="sora-2", input_reference=stage, size=..., seconds=...)` → poll `client.videos.retrieve()` every 5s → `client.videos.download_content(variant="video" | "thumbnail")`.
   - **Veo**: `run_google_veo_generation()` — `genai_client.models.generate_videos(model="veo-3.1-generate-preview", image=..., config=GenerateVideosConfig(person_generation="allow_all", aspect_ratio="16:9"))` → poll `operation.done` (wrapped in `call_veo_with_retry`) → download.
   - **Kling**: `run_kling_video_generation()` — HS256 JWT via `_generate_kling_jwt(KLING_ACCESS_KEY, KLING_SECRET_KEY)` → POST to Kling API → `_poll_kling_video` → download.
   - **Grok**: `run_xai_grok_video_generation()` — `POST https://api.x.ai/v1/videos/generations` (image as base64 data URI) → poll `GET /v1/videos/{request_id}` → download from ephemeral URL.
   - **Seedance**: `run_seedance_video_generation()` — `os.environ["FAL_KEY"] = ...` → `fal_client.run("bytedance/seedance-2.0/image-to-video", ...)` → download.
5. `background_tasks.start_video_generation()` runs the provider function in a thread with progress updates.
6. `build_video_export_paths()` creates folder in the product's animation root (`Animations/Postcards/…`, etc.). Saves stage ref PNG, MP4, thumbnail, metadata.
7. Optional: `stabilize_ar_video()` (OpenCV template match + affine) + `export_transparent_webm()` (FFmpeg chromakey → VP9 yuva420p).

### 6. Video edit / extend
- **Sora**: `run_openai_video_followup_generation()` with `input_video=<video_id>` — remix/edit/extend.
- **Veo 3.1**: `run_google_veo_extension_generation()` — `generate_videos(..., video=<prev_ref>)`, +8s.
- **Grok**: `run_xai_grok_extension_generation()` — `POST /v1/videos/extensions` with `video.url`, 2–10s.

### 7. Audio workspace (Apr 18+)
1. Pick animation (from `Animations/`) or upload video.
2. `detect_has_audio()` + sampled frames → `analyze_video_for_audio()` uses GPT-4o (OpenAI) as "audio director" → returns scene description + SFX plan + dialogue guess + music mood (JSON).
3. User edits SFX / voice / music prompts per layer.
4. Generate per layer: `generate_sfx` → ElevenLabs `text_to_sound_effects`; `generate_voice` → `text_to_speech.convert(model_id=...)`; `generate_music` → `music.compose`.
5. Optional lipsync: `detect_mouth_timing` (OpenCV Haar + motion fallback) → `generate_lipsync_audio` (GPT-4o writes lines per segment → ElevenLabs TTS per segment → FFmpeg `adelay` mix).
6. `mix_audio_layers()` composes layers with per-layer volume/EQ/reverb/pitch/pan/fades + master normalize/compressor.
7. `mux_audio_into_video()` attaches final audio to video.

### 8. Director Prompt Builder (video workspace)
1. Record or upload audio briefing.
2. Try cloud transcription (OpenAI `gpt-4o-mini-transcribe` chunked at 30s; or Gemini `gemini-3-flash-preview`).
3. Fallback to local `faster-whisper` with `base` model.
4. Rewrite transcription into polished animation prompt via `gpt-4o-mini`.
5. Auto-fill `video_prompt` session state; save audio to `outputs_video/director_briefings/`.

## Provider routing

```
                   ┌─────────────────────── app.py ───────────────────────┐
                   │   Image      Video             Audio       AR Publish │
                   └──┬──────────┬────────────────┬───────────┬───────────┘
                      │          │                │           │
         ┌────────────▼──┐  ┌────▼─────┐     ┌────▼────┐ ┌────▼───────────┐
         │ OpenAI SDK     │  │ OpenAI   │     │ OpenAI  │ │ eightwall_     │
         │ images.*       │  │ videos.* │     │ audio.* │ │ publish.py     │
         │ gpt-image-1.5  │  │ sora-2   │     │ 4o-mini │ │ + node CLI     │
         └────────────────┘  └──────────┘     │ -trans  │ │ + wrangler     │
                             ┌──────────┐     └─────────┘ └────────────────┘
                             │ Google   │     ┌─────────┐
                             │ GenAI    │     │ Gemini  │
                             │ veo-3.1  │     │ audio   │
                             └──────────┘     └─────────┘
                             ┌──────────┐     ┌─────────┐
                             │ xAI REST │     │ faster- │
                             │ grok-v   │     │ whisper │
                             └──────────┘     │ (local) │
                             ┌──────────┐     └─────────┘
                             │ Kling    │     ┌─────────┐
                             │ JWT      │     │ 11Labs  │
                             └──────────┘     │ TTS/SFX │
                             ┌──────────┐     │ /Music  │
                             │ fal      │     └─────────┘
                             │ Seedance │
                             └──────────┘
```

## Video model registry (`video_pipeline.VIDEO_MODEL_OPTIONS`)

| UI Label | Key | Provider | API Model | Default Size | Notes |
|----------|-----|----------|-----------|--------------|-------|
| Sora 2 | `sora-2` | OpenAI | `sora-2` | 1280×720 | Remix/extend via `video_id` |
| Veo 3.1 | `veo-3-1` | Google | `veo-3.1-generate-preview` | 1920×1080 | Extend +8s |
| Kling 2.6 Pro | `kling-v2-6-pro` | Kling | `kling-v2-6-pro` | 1920×1080 | HS256 JWT auth |
| Grok Video | `grok-imagine-video` | xAI | `grok-imagine-video` | 1280×720 | REST API |
| Seedance 2.0 | `seedance-2` | fal | `bytedance/seedance-2.0/image-to-video` | 1280×720 | fal-client |

Size/duration/resolution options live in `VIDEO_DURATION_OPTIONS_BY_API_MODEL`, `VIDEO_RESOLUTION_OPTIONS_BY_MODEL`, `VIDEO_SIZE_BY_MODEL_AND_RESOLUTION`, and provider-specific maps (`OPENAI_*`, `GOOGLE_*`, `XAI_*`, `KLING_VIDEO_SIZE_OPTIONS_BY_MODEL`, `FAL_VIDEO_SIZE_OPTIONS_BY_MODEL`). `CHROMA_KEY_OPTIONS` = Green/Blue/Red/Purple/Super light gray.

## `ar_plane_editor` component (Streamlit custom component)

Declared as `viz_ar_plane_editor` pointing at `assets/ar_plane_editor/` (single `index.html`, Three.js 0.160 via CDN importmap with `OrbitControls` + `TransformControls`).

**Inbound args** (`args` on `streamlit:render`):
- `postcard` — data URL of marker image (static texture in edit mode)
- `overlay` — data URL of static keyed PNG (fallback texture)
- `video` — data URL of MP4 (preview mode source)
- `chromaHex`, `chromaSimilarity`, `chromaSmoothness`, `chromaSpill` — shader uniforms (defaults 0.28 / 0.14 / 0.80; see `AR_CHROMA_DEFAULTS` in `app.py`)
- `aspectH` — marker plane aspect (height when width = 1.0)
- `transform` — `{ scale_x, scale_y, offset_x, offset_y, offset_z, rotation_z }`
- `height` — iframe height (`setFrameHeight`)

**Outbound** (`setComponentValue`):
- Numeric transform keys (same as above, fixed-decimal).
- `chroma_hex`, `chroma_similarity`, `chroma_smoothness`, `chroma_spill` when `_action == "chroma"`.
- `_rev` — incrementing int so Streamlit reruns trigger.
- `_action` — `"transform"` (gizmo mouseUp), `"autofit"`, `"reset"`, or `"chroma"` (slider mouseUp / color picker close).

**Scene graph**: `markerGroup` (postcard plane + red outline), `overlayGroup` (child with gizmo-attached `overlayMesh`), `editorHelpers` (two `GridHelper` + `AxesHelper`), `roomGroup` (procedural wood floor + walls, preview only), phone DOM (`phoneShell/Bezel/Screen/Notch/StatusBar/UrlBar/HomeBar`), `#vizStart` landing overlay, `#vizMute` toggle, `#chromaPanel` floating top-right (key color + presets, three sliders, Play/Stop button, Reset).

**Edit mode video handling** (Apr 20):
- `overlayMesh.material` starts as a static `MeshBasicMaterial` (pre-keyed PNG). When `args.video` is present, `ensureVideoMaterial()` builds a `ShaderMaterial` + `VideoTexture` immediately and swaps it onto the mesh so chroma sliders affect the visible overlay in real time.
- `primeFirstFrame()` briefly `play()`s the video muted, waits ~80ms for one frame to land in the texture, then `pause()`s. The GPU is idle after that — gizmo drags and chroma tuning stay instant.
- `chromaPlayEl` (▶ Play animation / ■ Stop animation) in `#chromaPanel` calls `togglePlayback()`. Video `play` / `pause` / `ended` events fire `syncPlayButton()` so the label matches playback.
- Chroma sliders: **`input`** event → local `updateChromaLocal()` updates shader uniforms live. **`change`** event → debounced `sendChromaDebounced()` posts back to Streamlit (only on mouseup). This prevents the Streamlit rerun from firing mid-drag, which was the main source of editor lag.
- Render-message handler skips `applyOverlayTransform()` when `state.userDragging` is true (set by TransformControls `dragging-changed`), and when the incoming transform is within 0.001 of the current — kills "snap back" flicker on chroma-triggered reruns.

**Preview mode**: `enterPreview()` hides gizmo/editor helpers, shows `roomGroup` (sets scene bg 0xe6d7bf), moves camera to `(0, 3.2, 3.8)`, shows `#vizStart`, re-parents `<canvas>` into `#phoneScreen`, adds `body.preview-mode` class (hides toolbars + `#chromaPanel`), swaps `overlayMesh.material` to the same `ShaderMaterial` (now paused + muted, `currentTime = 0`). `startArPlayback()` unmutes + plays (with autoplay fallback to muted). `exitPreview()` pauses + rewinds and keeps the video shader material on the mesh so chroma sliders remain live in edit mode (`syncPlayButton()` resets label to `▶ Play animation`).

**Chromakey shader** (Apr 18 simplification): BT.709 `rgbToChroma` + **binary `discard`** inside the key ball (`dist < similarity`) + a narrow spill-suppression fade just outside (`dist < similarity + smoothness` → desaturate toward BT.709 luma, scaled by `spill`). No neighbourhood sampling, no colour-bleed, no fractional alpha reaching the framebuffer — material is configured with `transparent: false; alphaTest: 0.5` on the A-Frame side so mobile Safari treats it as opaque. Identical shader source ships in all three sites: `assets/ar_plane_editor/index.html` (editor preview + phone preview), `templates/ar/gallery_page.html` (live gallery on Cloudflare), `templates/ar/image_target_page.html` (legacy single-experience).

## AR publishing / 8th Wall stack

**Single gallery project**: `AR OUTPUTS/vizualizer-ar/`. One Cloudflare Pages project (`vizualizer-ar`) hosts every experience; one QR scans the whole catalogue.

**Gallery HTML** (`templates/ar/gallery_page.html`, build `20260427-shared-video-v2-playkick`):
- A-Frame 1.5.0 + `@8thwall/xrextras@1` + `@8thwall/engine-binary@1` (CDN).
- `AFRAME.registerShader('chromakey-video', ...)` fragment shader for real-time keying on raw MP4s.  Schema includes a `ready` float uniform (default `0.0`) whose first-line guard `if (ready < 0.5) discard;` keeps the plane fully invisible until JS has a decoded first frame — prevents the "black box takes over the screen" failure mode where a pre-decode black GPU texture failed the chroma test and rendered a giant black quad.
- Reads `window.VIZUALIZER_GALLERY` JSON with `experiences[]`: each has `slug`, `title`, `aspect_w/h`, `overlay_relpath`, `target_data`, `chroma_hex`, `chroma_similarity/smoothness/spill`, `overlay_transform`.
- Plane dimensions + position + rotation derived from `overlay_transform`.  Scales come from `_ar_canvas_fit_transform` (in `app.py`) and are mirrored in `eightwall_publish.DEFAULT_OVERLAY_TRANSFORM`; `_migrate_legacy_entry` strips legacy `uv_crop` and refreshes stale scale values on every `rebuild_gallery_index()`.
- **Single-shared-`<video>` architecture (Apr 27)**: ONE `<video id="viz-shared-video">` element is created at page load and used by every plane.  Activating a postcard = swap `sharedVideo.src` to that postcard's `overlay.mp4` URL.  Tracking variable: `loadedSlug` (which slug's URL is currently bound).  Replaces the pre-Apr-27 "one `<video>` per postcard" architecture which exhausted iOS Safari's 3-4 hardware H.264 decoder slots and caused "first 2-3 cards work, the rest don't".  Audio is intrinsically singular — only one stream playing at any moment.
- **Activation state machine**: `makeActive(slug)` retires the previous card → sets the new plane `ready: 0` → calls `loadSlugIntoSharedVideo(slug, onReady)` which does `pause() → loadedSlug = slug → src = url → muted = true → preload = 'auto' → wire one-shot canplay/loadeddata listeners → call sharedVideo.play() to kick the iOS first-frame decode (catching AbortError when superseded) → onReady(true)` → `atomicStart(slug)`: re-asserts `play()` with `muted = userMutePref`, flips `ready: 1` for that plane in the same synchronous tick so subject + music appear together.  Only `xrimagefound` promotes a card — `xrimageupdated` never switches `activeSlug`.  `STALE_ACTIVE_MS = 500` allows a competing `xrimagefound` to promote past a stale active card if its `lastUpdateAt` has aged out.  Without the explicit `sharedVideo.play()` after the `src` swap, iOS Safari leaves `readyState` at 1 forever and the second / third card never decodes.
- **Grace window** (`GRACE_MS = 400`): when `xrimagelost` fires for the active slug, the plane stays visible + the video keeps playing for 400 ms so brief camera shake / occlusion doesn't pop the animation off-and-on.  At 400 ms the timer fires `sharedVideo.pause()` + `setPlaneReady(slug, false)`.  Replaces an earlier 3500 ms "leg room" window that bled audio between cards and prevented the next postcard from activating.  `STALE_ACTIVE_MS > GRACE_MS` is intentional (500 vs 400) — stale promotion can fire BEFORE the grace timer naturally expires.
- **Start-AR overlay dismissal**: `window.vizDismissStart` is defined in a standalone `<script>` BEFORE the main IIFE, and wired via FOUR redundant paths (inline `onclick`, inline `ontouchend`, document-level capture listeners, 600 ms safety setTimeout).  `#viz-start` + its button carry `touch-action: manipulation` to disable iOS Safari's 300 ms double-tap-zoom delay.  The button has NO `transform` animation (iOS hit-test flakes on transforming elements); the "breathing" pulse is a `box-shadow` + `filter` animation instead.  See `brain/decisions.md` for the DO-NOT-REGRESS contract.
- **iOS unmuted-autoplay unlock**: under the Start-AR gesture, we point `sharedVideo.src` at the first experience's `overlay.mp4` and call `sharedVideo.play()` with `muted = false`.  iOS grants the unmuted-autoplay privilege on the element for the rest of the session.  Subsequent `src` swaps inherit the privilege as long as we never call `sharedVideo.load()` (only `pause() → src = url → play()`).  See the 2026-04-23 contracts in `brain/decisions.md`.

**Per-experience HTML** (`templates/ar/image_target_page.html`) — legacy single-marker page; still supported for per-postcard bundles.

**Image-target generation**: `tools/ar/generate_image_target.mjs` wraps `@8thwall/image-target-cli` + `sharp` for centered crop (portrait/landscape-aware). Writes `image-targets/<slug>.json` + `_original` / `_cropped` / `_thumbnail` / `_luminance` assets.

**Cloudflare deploy** via `wrangler`:
- `_resolve_wrangler_cmd()` → `node_modules/.bin/wrangler` (or `wrangler` on PATH).
- `wrangler whoami` / `pages project list` / `pages project create --production-branch main` / `pages deploy AR OUTPUTS/vizualizer-ar --project-name vizualizer-ar --branch main --commit-dirty=true`.
- Stable URL: `AR_PUBLIC_DOMAIN` if set, else `https://vizualizer-ar.pages.dev`.

**Manifest** (`AR OUTPUTS/vizualizer-ar/manifest.json`):
```json
{
  "title": "Vizualizer",
  "experiences": [
    {
      "slug": "turtle-underwater",
      "title": "Turtle Underwater",
      "aspect_w": 1.0,
      "aspect_h": 1.33,
      "overlay_relpath": "experiences/turtle-underwater/overlay.mp4",
      "target_data": { ...8th Wall CLI output... },
      "overlay_pix_fmt": "yuv420p",
      "overlay_has_alpha": false,
      "chroma_hex": "#00ff00",
      "chroma_similarity": 0.28,
      "chroma_smoothness": 0.14,
      "chroma_spill": 0.80,
      "overlay_transform": { "scale_x": 1.0, "scale_y": 1.0, "offset_x": 0.0, "offset_y": 0.0, "offset_z": 0.0, "rotation_z": 0.0 },
      "extra": {}
    }
  ]
}
```
(`source_image` is stripped from the embedded JSON when `rebuild_gallery_index()` runs.)

## Module summaries

### `app.py` (~20,500 lines)
Streamlit shell; all UI; provider orchestration; session state; custom CSS. 100+ `render_*` functions. Single custom component declaration (`viz_ar_plane_editor` at `assets/ar_plane_editor`). AR is a single function (`render_ar_setup_page`) that renders both steps + publish.

Idea-generation panels (vision-driven, GPT-4o):
- `generate_animation_ideas` / `render_animation_idea_generator` — 4 ideas, 2×2 grid, animation prompts that preserve the postcard subjects exactly.
- `generate_slogan_ideas` / `render_slogan_idea_generator` — 6 souvenir-ready slogans, 2×3 grid, mixed tones (pun / sweet / retro / cheeky / classic / bold), G-rated.  Mounted under the Slogan text input on the AR setup page.

Key function families:
- **Shell**: `main`, `_main_body`, `render_app_header`, `render_app_footer`, `inject_app_styles`, `_render_library_dialog`.
- **Front artwork**: `render_front_artwork_controls`, `render_latest_run`, batch helpers, crop editor.
- **Postcard back**: `render_postcard_back_workspace`, `render_postcard_back_results`, `render_latest_back_run`, `render_latest_final_pair_run`.
- **QR**: `render_qr_integration_workspace`, `render_qr_integration_center_preview`, `render_qr_source_pick_controls`, `render_latest_qr_run`.
- **PNG converter**: `render_png_converter_workspace`.
- **Video**: `render_video_workspace`, `render_latest_video_run`, `render_video_full_gallery`, `render_video_edit_extend_panel`, `render_video_director_prompt_builder`.
- **Audio**: `render_audio_workspace`.
- **AR**: `render_ar_setup_page` (only caller; inlines Step 1 + Step 2 + publish).
- **Library**: `render_visual_library`, `render_design_gallery`, `render_comparison_workspace`, `render_right_library_panel`, `render_image_control_rail`.
- **Providers**: `run_openai_video_generation`, `run_google_veo_generation`, `run_kling_video_generation` (+ `_generate_kling_jwt`, `_poll_kling_video`), `run_xai_grok_video_generation`, `run_seedance_video_generation`, + extension counterparts.

### `eightwall_publish.py` (~1,760 lines)
See dedicated constants + functions list in `api-contract.md`. Key exports: `slugify`, `add_experience_to_gallery`, `remove_experience_from_gallery`, `rebuild_gallery_index`, `deploy_gallery`, `load_gallery_manifest`, `save_gallery_manifest`, `gallery_public_url`, `gallery_qr_path`, `save_finalized_pair`, `finalized_pair_dir_for`, `generate_qr_png`, `is_wrangler_authenticated`, `detect_chroma_backdrop_hex`, `probe_image_aspect`, `process_image_target`, `ARPublishError`, `DEFAULT_OVERLAY_TRANSFORM`.

### `video_pipeline.py` (~950 lines)
`VIDEO_MODEL_OPTIONS`, provider size/resolution/duration maps, `CHROMA_KEY_OPTIONS`, `VIDEO_STAGE_SIZE = (1792,1024)`, `XAI_PROMPT_CHAR_LIMIT = 4096`. Stage refs: `create_ar_stage_reference`, `create_sticker_ar_stage_reference`. Prompt builders: `_build_seedance_ar_video_prompt`, `build_ar_video_prompt`. Paths: `build_video_export_paths`. Post: `stabilize_ar_video` (OpenCV + x264), `export_transparent_webm`, `export_transparent_webm_hq` (OpenCV + VP9 yuva420p). No layered / master-split code exists.

### `audio_pipeline.py` (~920 lines)
`AUDIO_OUTPUTS_DIR = outputs_audio/`, `ELEVENLABS_TTS_MODELS`, `ELEVENLABS_SFX_MODELS`, `VOICE_PRESETS`, `DEFAULT_VOICE_ID = "JBFqnCBsd6RMkjVDRZzb"`. Dataclasses: `AudioLayerSettings`, `MixerSettings`, `AudioProject`, `MouthSegment`. Functions: `analyze_video_for_audio` (GPT-4o), `generate_sfx/voice/music`, `list_voices`, `mix_audio_layers`, `mux_audio_into_video`, `detect_mouth_timing`, `generate_lipsync_audio`, `detect_has_audio`. Env: API keys passed in as args (none read via `os.getenv`).

### `image_pipeline.py` (~380 lines)
Constants: `TARGET_WIDTH_PX = 1410`, `TARGET_HEIGHT_PX = 1875`, `TARGET_DPI = 300`. Functions: `compute_crop_box`, `compute_adjusted_crop_box`, `process_postcard_image`, `process_sticker_image`, `apply_sticker_die_cut_mask`, `create_crop_overlay_preview`, `create_processed_preview`, `validate_output_image`. Returns `ProcessedArtworkResult`, `OutputValidation`.

### `product_specs.py` (87 lines)
Canonical specs for all three surfaces:
- Postcard: 1410×1875 @ 300 DPI (from `image_pipeline`).
- Sticker: artboard 4×5" (1200×1500), die-cut min 3.5×4.5", max 3.75×4.75".
- Screen print: 14×15" (4200×4500).
- Output dir routers: `primary_image_output_dir`, `video_output_dir_for_product`, `is_sticker_product`, `is_screen_print_product`, `video_asset_label_for_product`, `artwork_target_pixels`.

### `utils.py` (~550 lines)
Path constants: `ROOT_DIR`, `DESIGNS_DIR`, `DESIGNS_POSTCARDS_DIR`, `DESIGNS_STICKERS_DIR`, `DESIGNS_SCREEN_PRINTS_DIR`, `ANIMATIONS_DIR`, `ANIMATIONS_POSTCARDS_DIR`, `ANIMATIONS_STICKERS_DIR`, `ANIMATIONS_SCREEN_PRINTS_DIR`, `LIVE_PRODUCTS_DIR`, `LIVE_POSTCARD_SEA_LIFE_DIR`, `AUDIO_DIR`, `LEGACY_OUTPUTS_DIR`, `LEGACY_OUTPUTS_VIDEO_DIR`, `OUTPUTS_DIR` (= Designs/Postcards), `OUTPUTS_VIDEO_DIR` (= Animations/Postcards), `FINAL_PAIRS_LEGACY_DIR`, `PNG_EXPORTS_DIR`, `TRANSPARENT_CACHE_DIR`, `CUSTOM_TEMPLATES_PATH`. Re-exports product-specific dirs from `product_specs`. Helpers: `ensure_storage`, template I/O, `sanitize_filename_base`, `build_generation_paths`, `build_static_design_paths`, `build_final_pair_paths`, `next_available_path`, `save_generation_metadata`, `load_recent_generation_history`, `load_recent_image_records`, `summarize_text`. Dataclasses: `GenerationPathSet`, `StaticDesignPaths`, `FinalPairPaths`.

### `prompts.py` (~1,200 lines)
Global rule strings (`FRAMING_INSTRUCTION`, `SOUVENIR_FOUNDATION`, `ADULT_SOUVENIR_AUDIENCE_RULE`, `BACKGROUND_SPECIFICITY_RULE`, `CONTEMPORARY_FINISH_RULE`, `FLORIDA_LOCATION_RULE`, `ANIMATION_READY_RULE`, `RACK_REFERENCE_RULE`, `HUMAN_ILLUSTRATION_ONLY_RULE`, `STYLE_CONSISTENCY_RULE`, `DESIGN_TEMPLATE_AND_STYLE_LOCK`), sticker + screen-print specs.  `FLORIDA_LOCATION_RULE` is locked to iconic **vacation** Florida (beach / Miami / Key West / Everglades-airboat / tiki / palm-lined coast) and forbids ecology-documentary Florida (mangrove-tunnel wildlife, salt marsh, deep cypress swamp) — fauna is referenced by **common name only** (turtle / shark / dolphin / alligator / manatee / flamingo / octopus / axolotl / Skunk Ape / pelican), not by species (no loggerhead / bottlenose / hammerhead / spoonbill / tarpon / sailfish / Florida panther).  `ANIMATION_READY_RULE` forces every generation to be built around one clear primary animated element plus 1–2 light secondary motions so the postcard is ready for the later AR animation loop; it is wired into `build_generation_prompt` alongside the Florida + contemporary rules. **Design templates (9)**: `DESIGN_TEMPLATE_LABELS` → `Modern Souvenir Poster`, `Realistic Nature & Wildlife`, `Linocut & Woodblock Print`, `Cinematic Digital Painting`, `3D Vacation Scenes with Humans`, `Vibrant Hero Digital Illustration`, `Graphic Editorial Poster`, `Vector Commercial Illustration`, `Soft Illustrated Painting`; each has a `DESIGN_TEMPLATE_GUIDANCE` paragraph (concept/rendering direction) and 4–5 scoped style presets inside `DESIGN_TEMPLATE_STYLE_PRESETS` (~44 scoped presets total). The global "no cartoon" ban is **template-scoped**: `Vector Commercial Illustration` guidance + its preset prompts explicitly welcome **polished adult-commercial cartoon mascot illustration** (dimensional shading, painterly fills, confident clean line work — Hawaiian-shirt shark, guitar-playing alligator, Bigfoot surfer). All other templates' preset prompts still carry the full "NOT preschool / NOT 1930s rubber-hose / NOT Saturday-morning kids-TV / NOT chibi big-eye / NOT halftone-retro" suffix. This split is implemented as two per-preset suffixes (`MASCOT_OK` for Vector prompts, `NOT_CART` everywhere else) applied to the body of each preset. `STYLE_CATEGORIES` is an alias of `DESIGN_TEMPLATE_STYLE_PRESETS` so legacy accessors (`get_style_category_names`, `get_style_names_for_category`, `serialize_style_catalog`) still resolve against the same 9 buckets. `STYLE_PRESETS` (flat) is derived from `STYLE_CATEGORIES`. **Prompt presets (48 + blank, rack-aligned)**: `PROMPT_PRESETS` is the 48 slogan-free Florida postcard concepts, explicitly tilted toward the gaps the user didn't already have approved (painterly humans + graphic-editorial silhouettes + text posters), split **28 animal / 20 non-animal**, with strict per-animal quotas (Bigfoot 4, turtle 5, shark 4, dolphin 3, alligator 3, manatee 2, flamingo 2, pelican 2, octopus 1, axolotl 1, dog 1, mermaid 1).  Template distribution of the 48: **12 × 3D Vacation Scenes with Humans** (pirate, pinup, jet-ski couple, yoga woman, mermaid, beach wedding, family day, sunrise surfer, pool couple, catamaran, snorkeler+turtle, paddleboarder+manatee), **8 × Vector Commercial Illustration** (polished adult cartoon mascot: 2 Skunk Ape, 2 alligator, 1 shark, 1 baby turtle, 1 pelican, 1 dog), **7 × Graphic Editorial Poster** (yoga silo, yoga group, biker silo, surfer silo, Paradise-Found sailboat, flamingo gradient, Save-the-Turtles vintage stamp), **7 × Realistic Nature & Wildlife** (painterly realistic turtle / dolphin / alligator / manatee / pelican / flamingo / octopus), **5 × Modern Souvenir Poster** (pink convertible, Miami Art Deco night, Everglades airboat, 2 text-poster cards), **4 × Vibrant Hero Digital Illustration**, **3 × Cinematic Digital Painting**, **2 × Soft Illustrated Painting**.  Every preset carries an explicit `ANIMATION FOCUS:` line naming the primary animated element for the later AR loop, and a `"Blank custom prompt"` entry is appended. Every preset is tagged via `PROMPT_PRESET_TEMPLATES` (preset → design template) and `PROMPT_PRESET_STYLE_PRESETS` (preset → scoped style). Picking a preset in the UI auto-fills the design prompt AND snaps the design template + style preset to match (see `sync_prompt_with_preset` in `app.py`). Slogan text is NEVER baked into preset prompts — the `slogan_art.py` pipeline generates transparent-PNG slogan overlays that are composited at AR-setup time. Text-poster and vintage-stamp prompts explicitly reserve generous slogan real estate in the artwork. `VARIATION_STRENGTH_INSTRUCTIONS`. Builders: `build_generation_prompt`, `build_variation_prompt`, `build_edit_prompt`, `build_sticker_redesign_prompt`, `build_screen_print_conversion_prompt`. Accessors: `get_prompt_preset_names`, `get_prompt_preset_template`, `get_prompt_preset_style`, `get_design_template_names`, `get_style_names_for_design_template`, `resolve_style_preset_for_prompt`, `summarize_style_preset`, `serialize_style_catalog`, `get_style_category_names`, `get_style_names_for_category`. **Slogan graphic prompt lives in `slogan_art.py`** (`build_slogan_graphic_prompt`).

### `slogan_art.py` (~1,745 lines)
Dataclasses: `FrontPlacement`, `FrontSloganEditPlan`, `SloganPlacementSettings` (scale, offset, rotation, warp, text/line spacing). Pipelines:
- **AI slogan graphic**: `build_slogan_graphic_prompt` (text shape + layout guidance).
- **In-paint flow**: `plan_front_slogan_edit` → `create_front_slogan_edit_mask` → `create_front_slogan_edit_preview` → `build_front_slogan_edit_prompt`.
- **Placement**: `transform_slogan_art`, `compose_slogan_on_front`, `get_front_slogan_safe_box`, `prepare_slogan_art_for_overlay`, `placement_from_click`, `alpha_composite_unbounded`, `compute_art_position_in_box`.
- **Procedural fallback**: `render_slogan_wordmark`, `render_front_slogan_art`, `apply_slogan_to_front_design`, `extract_front_slogan_art`, theme/texture helpers (`_detect_theme`, `_extract_texture_crop`, `_build_theme_pattern`, accents, bubbles, sparkles), `apply_warp_effect` (arch up/down, wave, flag, pinch).

### `qr_integration.py` (~880 lines)
Constants: `QR_PLACEMENT_AUTO`, `QR_PLACEMENT_OPTIONS` (9 zones + auto), `QR_TEMPLATE_PATH`, `QR_TEMPLATE_FRAME_INDEX`, `QR_TEMPLATE_QR_BOX_RATIO`, `QR_TEMPLATE_QR_VERTICAL_NUDGE_RATIO`. Public: `render_qr_integrated_front(badge_scale_pct=30, qr_scale_pct=100, ...)`, `render_scan_watch_badge`, `create_test_qr_image`, `choose_qr_placement`, `QRPlacementResult`. Fixed production scales (`QR_BADGE_FIXED_SCALE_PCT`, `QR_CODE_FIXED_SCALE_PCT`) live in `app.py`.

### `postcard_back.py` (~610 lines)
Constants: `BACK_TARGET_WIDTH_PX=1500`, `BACK_TARGET_HEIGHT_PX=1950`, `BACK_TARGET_DPI=300`, `BORDER_WIDTH_INCHES=0.125`. Public: `PostcardBackConfig`, `format_serial_number`, `render_postcard_back`, `render_postcard_back_with_slogan_art`, `save_postcard_back_preview`, `save_postcard_back_tiff`, `get_back_slogan_box`, `get_back_slogan_movement_box`.

### `design_library.py` (~405 lines)
`FinalPostcardDesign`, `list_final_postcard_designs`, `load_postcard_design_image`, `load_postcard_design_preview`, `extract_primary_colors_from_design`, `resolve_final_postcard_designs_dir`. Constants: `DEFAULT_BORDER_COLORS`, supported extension sets, `POSTCARD_FOLDER_CANDIDATES`, `POSTCARD_FILE_PATTERN`. Optional PyMuPDF renders `.ai` / `.pdf` with subprocess fallback.

### `background_tasks.py` (152 lines)
Thread-based background runner. `_MAX_VIDEO_TASK_SECONDS = 50*60`. Public: `start_video_generation(session_id, target_fn, kwargs, extra_steps)`, `update_task_progress`, `get_task_status`, `clear_task`, `is_running`. Stdlib only.

## Async / background job lifecycles

### Sora (OpenAI)
1. `client.videos.create(model, prompt, input_reference, seconds, size, timeout=300)` → job `{id, status:"created"}`.
2. Poll `client.videos.retrieve(id)` every 5s. Terminal: `completed` | `succeeded` | `failed` | `cancelled` | `expired`.
3. Global timeout 30 min.
4. `client.videos.download_content(id, variant="video"|"thumbnail").write_to_file(path)`.

### Veo (Google)
1. `genai_client.models.generate_videos(model, prompt, image, config)` → operation.
2. Poll `operation.done` (wrapped in `call_veo_with_retry` for capacity errors). 15-min timeout.
3. Download video bytes from completed operation result.

### Kling (Kling)
1. `_generate_kling_jwt(KLING_ACCESS_KEY, KLING_SECRET_KEY)` → HS256 JWT.
2. POST to Kling image2video endpoint with JWT bearer → task id.
3. `_poll_kling_video(task_id, jwt)` every few seconds → download MP4 URL.

### Grok (xAI REST)
1. `POST https://api.x.ai/v1/videos/generations` with prompt + image data URI + duration + aspect + resolution → `{request_id}`.
2. `GET https://api.x.ai/v1/videos/{request_id}` every 5s → `{status, video:{url, duration}}`.
3. Extensions: `POST /v1/videos/extensions` with `video.url` + duration.

### Seedance (fal)
1. `os.environ["FAL_KEY"] = ...`.
2. `fal_client.run("bytedance/seedance-2.0/image-to-video", arguments={...})` → result dict.
3. Download video.

## Storage layout

| Directory | Contents |
|-----------|----------|
| `Designs/Postcards/{slug}/` | `*_source.png`, `*.tiff`, `*_metadata.json`, `reference_assets/` |
| `Designs/Stickers/{slug}/` | same, die-cut masks applied at finalization |
| `Designs/Screen Prints/{slug}/` | same, 14×15" TIFF |
| `Designs/_user_uploads/` | User-uploaded source assets |
| `Animations/Postcards/{slug}/` | `*_stage_reference.png`, `*_animation.mp4`, `*_thumbnail.png`, `*_metadata.json` |
| `Animations/Stickers/{slug}/` | same |
| `Animations/Screen Prints/{slug}/` | same |
| `Animations/_transparent_cache/` | Cached keyed WebMs + transparent derivatives |
| `Live Products/Postcard Sea Life Line/{slug}/` | `finalized_front.tiff`, `finalized_back.tiff`, `front.png`, `back.png`, `slogan.png`, `qr.png`, `animation.mp4`, `animation.webm`, `metadata.json` |
| `AR OUTPUTS/vizualizer-ar/` | `index.html`, `manifest.json`, `qr.png`, `.deploy_state.json`, `experiences/{slug}/overlay.mp4` + `image-targets/` |
| `AR OUTPUTS/_staging/` | Ephemeral uploads during AR setup |
| `AR OUTPUTS/.legacy-per-postcard-bundles/` | Archived pre-gallery per-postcard experiences |
| `MP4s/` | Flat archive — every `*_animation.mp4` ever generated, copied from `Animations/...` by `mirror_animation_mp4_to_flat_archive()` for easy scrolling outside the structured tree |
| `outputs_audio/` | ElevenLabs TTS/SFX/Music + mixed output + muxed video |
| `outputs/` | Legacy pre-reorg postcard runs (preserved) |
| `outputs_video/` | Legacy pre-reorg video runs (preserved); `director_briefings/` for audio briefings |
| `finalpostcarddesigns/` | Source `.ai`/`.pdf` final postcard design library |

## Browser / format strategies

- TIFF previews: Pillow opens TIFF → RGB → PNG bytes → `st.image()`.
- AI/PDF previews: PyMuPDF renders page to pixmap.
- Production TIFFs: LZW, 300 DPI, RGB; validated by reopen.
- Video overlay keying: **client-side WebGL fragment shader** on raw H.264 MP4 (BT.709 chroma distance). Avoids server-side VP9 yuva alpha encode entirely. `export_transparent_webm*` remains available for non-AR use cases.
- Gallery QR: `qrcode` library → PNG; URL = `resolve_public_base_url(GALLERY_PROJECT_NAME)`.
