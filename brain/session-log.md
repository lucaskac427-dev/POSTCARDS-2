# Session Log

## 2026-04-01

### Phase 1: Initial Project Setup
- Created `app.py` with Streamlit UI, OpenAI image generation integration, and basic postcard workflow.
- Created `image_pipeline.py` with crop, resize, TIFF export, and output validation.
- Created `prompts.py` with framing instruction, style categories, style presets, and design templates.
- Created `utils.py` with filename sanitization, path generation, and metadata helpers.
- Created `requirements.txt`, `.env.example`, `.gitignore`, `README.md`.
- Initial output spec locked: 1425×1875 px, 300 DPI, RGB TIFF, LZW compression.
- Commit: `Initial commit for postcard-tool`.

### Phase 2: Iteration Workflows
- Added Create Variations mode with light/medium/major strength controls.
- Added Edit Existing mode with direct edit instructions.
- Added manual crop control panel with horizontal/vertical offset, zoom, auto-crop revert.
- Added recent image history for selecting base images.
- Commit: `Add iteration workflows and manual crop controls`.

## 2026-04-08

### Phase 1: Full Production Suite
- Added layered image generation (separate subject + background from single concept prompt).
- Created `postcard_back.py` with full back layout renderer.
- Created `slogan_art.py` with slogan graphic generation, transform, warp, and placement.
- Created `qr_integration.py` with PSD template badge, dead-space scoring, and 9-zone placement.
- Created `design_library.py` for discovering and loading final postcard designs.
- Added PNG converter workspace.
- Added batch generation mode (2/4/6/8).
- Added reference asset uploads (images, video frames, text files).
- Added microphone transcription for prompts.
- Added gallery, bookmarks, and comparison tab.
- Added custom design templates and custom style templates.
- Three-root export for layered images: `SUBJECT IMAGES/`, `BACKGROUND IMAGES/`, `FINAL CONCEPT IMAGES/`.
- Paired front+back TIFF export to `outputs2/`.
- QR-integrated front export to `outputs2/`.
- Commit: `Ship postcard production suite`.

### Phase 2: Video / AR Animation
- Added Video workspace with full AR animation pipeline.
- Integrated OpenAI Sora (sora-2, sora-2-pro) with job create → poll → download lifecycle.
- Integrated Google Veo (veo-3, veo-3.1) with operation polling.
- Added chroma-key stage reference creation for Postcard and Sticker asset types.
- Added motion intensity, camera motion, loop mode, AR-safe framing, intense AR animation controls.
- Added Director Prompt Builder with cloud transcription and local `faster-whisper` fallback.
- Added layered video mode with master-then-split approach and frame-by-frame difference mapping.
- Added transparent WebM export via FFmpeg colorkey.
- Added video edit/extend for Sora (remix via video ID) and Veo 3.1 (extend by 8s).
- Three-root video export: `SUBJECT VIDEOS/`, `BACKGROUND VIDEOS/`, `FINAL CONCEPT VIDEOS/`.
- Files created/modified: `app.py`, `video_pipeline.py`, `utils.py`, `prompts.py`, `README.md`, `PROJECT_FOUNDATION.md`.

## 2026-04-11

- Multiple layered video animation generations for testing (great white shark, bigfoot concepts).
- Iterated on subject/background video split quality across v1–v9 versions.
- Generated background images and subject images for new postcard concepts.

## 2026-04-12

### Phase 1 — Project memory
- Created `brain/` project memory folder with 7 documentation files.
- Files created: `brain/README.md`, `brain/project-overview.md`, `brain/architecture.md`, `brain/api-contract.md`, `brain/decisions.md`, `brain/next-steps.md`, `brain/session-log.md`.

### Phase 2 — xAI Grok Video provider
- Added `grok-imagine-video` (720p) as a new video model option in `video_pipeline.py`.
- Added `XAI_API_KEY` to `.env.example` and `requests` to `requirements.txt`.
- Created `run_xai_grok_video_generation()` and `run_xai_grok_extension_generation()` in `app.py` using xAI REST API (no SDK — Python 3.9 compat).
- Wired xAI provider routing for single generation, layered generation, and video extension.
- Updated `brain/` files: `architecture.md`, `project-overview.md`, `api-contract.md`, `session-log.md`.
- Files modified: `app.py`, `video_pipeline.py`, `requirements.txt`, `.env.example`.

## 2026-04-13

### Phase 1 — AR workflow integration
- Stood up `eightwall_publish.py` module wrapping the 8th Wall OSS runtime (A-Frame 1.5.0 + `@8thwall/xrextras@1` + `@8thwall/engine-binary@1`).
- Added `tools/ar/generate_image_target.mjs` — Node wrapper around `@8thwall/image-target-cli` + `sharp` for centered-crop image targets.
- Added `templates/ar/image_target_page.html` for per-experience pages.
- Added "AR time" workspace that receives slogan + QR + postcard back in one finalization step.
- Installed `node_modules/` with `wrangler`, `@8thwall/image-target-cli`, `sharp`.

### Phase 2 — Cloudflare Pages single-project gallery
- Designed the single-gallery model: one Cloudflare Pages project (`vizualizer-ar`), one QR code for the entire postcard catalogue, every postcard is an entry in `AR OUTPUTS/vizualizer-ar/manifest.json`.
- Added `templates/ar/gallery_page.html` (multi-marker `xrextras-named-image-target`, chromakey shader).
- Added gallery functions in `eightwall_publish.py`: `load_gallery_manifest`, `save_gallery_manifest`, `add_experience_to_gallery`, `remove_experience_from_gallery`, `rebuild_gallery_index`, `deploy_gallery`, `gallery_public_url`.
- `AR_PUBLIC_DOMAIN` env var supported for custom public URL.
- `deploy_gallery()` uses `node_modules/.bin/wrangler` + `wrangler pages deploy`.
- Added `CLOUDFLARE_API_TOKEN` + `CLOUDFLARE_ACCOUNT_ID` to `.env.example`.

## 2026-04-14

### WebGL chromakey + legacy migration
- Replaced server-side VP9 yuva420p alpha encoding with a client-side WebGL fragment shader (`chromakey-video`, BT.709 distance + smoothstep + spill) on both `gallery_page.html` and `image_target_page.html`.
- Overlays now ship as raw H.264 MP4s; shader parameters (`chroma_hex`, `chroma_similarity`, `chroma_smoothness`, `chroma_spill`) are per-experience manifest fields.
- Fixed audio playback by dropping the alpha video pipeline (MP4 plays with audio on all mobile browsers).
- Added `tools/ar/rekey_gallery_overlays.py` — migrates existing `overlay.webm` entries to keyed `overlay.mp4`, with `.bak` backups, `--dry-run`, `--only <slug>`. Re-runs `save_gallery_manifest` + `rebuild_gallery_index` + `deploy_gallery`.
- Re-keyed turtle + alligator published experiences without manual republish.

## 2026-04-15

### AI slogan re-baseline
- Moved slogan graphic prompt into `slogan_art.py` (`build_slogan_graphic_prompt`).
- Added masked in-paint flow: `plan_front_slogan_edit` → `create_front_slogan_edit_mask` → `client.images.edit(..., mask=...)` → `create_front_slogan_edit_preview`.
- Introduced `AR_SLOGAN_CACHE_DIR` (under `_user_uploads/`) to cache generated slogan graphics keyed by prompt; slider movement no longer triggers API calls.
- Slogan generation auto-runs when finalizing if no slogan exists.

## 2026-04-16

### Kling 2.6 Pro + Seedance 2.0 video providers
- Added `run_kling_video_generation()` with HS256 JWT (`_generate_kling_jwt`) + `_poll_kling_video` polling.
- Added `run_seedance_video_generation()` using `fal-client`; `os.environ["FAL_KEY"]` set at call site.
- Added `_build_seedance_ar_video_prompt()` in `video_pipeline.py` (Seedance-specific prompt shape).
- Updated `VIDEO_MODEL_OPTIONS`, size/duration maps, and `.env.example` (`KLING_ACCESS_KEY`, `KLING_SECRET_KEY`, `FAL_KEY`).
- Added `PyJWT>=2.8.0` and `fal-client>=0.5.0` to `requirements.txt`.
- All five providers now use the `background_tasks.start_video_generation` runner.

## 2026-04-17

### Product surfaces: Sticker + Screen print
- Created `product_specs.py` with canonical dimensions: postcard 1410×1875, sticker 1200×1500 (artboard) with 3.5–3.75" × 4.5–4.75" die-cut range, screen print 4200×4500 (14×15").
- Added top-bar product switch (`?pt=Postcard|Sticker|Screen print`) + `_session_product_type()` + `is_sticker_product`, `is_screen_print_product`, `primary_image_output_dir`, `video_output_dir_for_product`.
- Added `build_sticker_redesign_prompt` + `build_screen_print_conversion_prompt` in `prompts.py`.
- Added `process_sticker_image` + `apply_sticker_die_cut_mask` in `image_pipeline.py`.

## 2026-04-18

### Folder reorganization + cleanup
- Retired `SUBJECT IMAGES/`, `BACKGROUND IMAGES/`, `FINAL CONCEPT IMAGES/`, `SUBJECT VIDEOS/`, `BACKGROUND VIDEOS/`, `FINAL CONCEPT VIDEOS/`, `PNG OUTPUTS/`, `PRODUCT OUTPUTS/`, `REELS OUTPUTS/`, and `outputs2/`.
- Added new root layout: `Designs/{Postcards,Stickers,Screen Prints,_user_uploads}`, `Animations/{Postcards,Stickers,Screen Prints,_transparent_cache}`, `Live Products/<product line>/<slug>/`, `AR OUTPUTS/{vizualizer-ar/,_staging/,.legacy-per-postcard-bundles/}`, `outputs_audio/`.
- Legacy `outputs/` and `outputs_video/` preserved as `LEGACY_OUTPUTS_DIR` + `LEGACY_OUTPUTS_VIDEO_DIR` (still scanned by history loaders).
- Updated `utils.py` with all new directory constants; `product_specs.py` re-exports product-specific roots.

### Feature pruning
- Removed "edit animation" from video workspace (no provider supports arbitrary MP4 editing; only Sora `input_video` works and lives in Remix/Extend).
- Removed "separate subject and background" from image workspace and the layered video master-then-split flow.
- Removed standalone Reels workspace.

### UI chrome overhaul
- AR setup promoted to always-visible in top bar with enlarged pill.
- Brand + Calm-mode pills moved to new footer; added "Library" pill that opens `_render_library_dialog` via `?library=1`.
- Full-width single-column AR workspace; three-column layout preserved for other Image workspaces.

### Audio workspace launch
- Added `audio_pipeline.py` (921 lines) + `render_audio_workspace` in `app.py`.
- GPT-4o "audio director" analyzes sampled video frames → JSON plan.
- ElevenLabs TTS (`eleven_v3` default), SFX (`eleven_text_to_sound_v2`), Music (`client.music.compose`).
- Mouth-timing detection via OpenCV Haar + motion-diff fallback; lipsync TTS per segment with FFmpeg `adelay` mix.
- Multi-layer mixer (volume/EQ/reverb/pitch/pan/fades + master normalize + compressor); `mux_audio_into_video` for final.
- `outputs_audio/` created; `ELEVENLABS_API_KEY` now required for audio mode.

### Finalization spec update
- Postcard front: **1410×1875** (was 1425×1875) to match the AR print template exactly.
- Slogan export on transparent background.
- TIFF imports allowed for AR setup source.
- Added `save_finalized_pair` in `eightwall_publish.py` writing the full bundle to `Live Products/Postcard Sea Life Line/<slug>/`: `front.png`, `back.png`, `slogan.png`, `qr.png`, `animation.mp4`, `animation.webm`, `finalized_front.tiff`, `finalized_back.tiff`, `metadata.json`.

## 2026-04-19

### 3D AR plane editor (Streamlit custom component)
- Built `viz_ar_plane_editor` at `assets/ar_plane_editor/index.html` — Three.js 0.160 + OrbitControls + TransformControls via CDN importmap.
- Scene: `markerGroup` (postcard + red outline) + `overlayGroup` (child with gizmo) + `editorHelpers` (two GridHelper + AxesHelper).
- Chromakey shader ported from the A-Frame gallery (BT.709 distance + smoothstep + spill) so the preview matches live.
- `postMessage` protocol: inbound `{postcard, overlay, video, chromaHex, chromaSimilarity, chromaSmoothness, chromaSpill, aspectH, transform, height}`; outbound `{scale_x, scale_y, offset_x, offset_y, offset_z, rotation_z, _rev, _action}` with `_action` in `{"transform","autofit","reset"}`.
- `DEFAULT_OVERLAY_TRANSFORM` in `eightwall_publish.py` now includes `offset_z` (vertical lift) persisted into the manifest.

### Preview mode (on-demand phone mockup)
- Phone chassis + `roomGroup` (procedural wood floor + walls) hidden unless "Preview" is tapped.
- `enterPreview()` moves camera to `(0, 3.2, 3.8)`, swaps `overlayMesh` to `ShaderMaterial` fed by an `HTMLVideoElement` (paused + muted), shows `#vizStart` landing screen and `#vizMute` button.
- `startArPlayback()` unmutes + plays video on user tap (browser autoplay compliance); falls back to muted if `play()` rejects.
- `exitPreview()` re-parents the canvas out of `#phoneScreen`, restores static material, hides room, restores camera.

### Instant gizmo updates
- Root cause of "laggy gizmo + loading screen": `setComponentValue` already triggers one Streamlit rerun; app.py was calling `st.rerun()` again for `_action="transform"` payloads, causing a full iframe reload.
- Fixed by only reacting to transforms (updating session state) without a second `st.rerun()`.

### Two-step AR setup + Library modal
- Collapsed AR setup into two steps inside `render_ar_setup_page`:
  - Step 1 — Finalize design (left: slogan/QR/back controls; middle: front + back live previews; right: placement + QR sliders + print dimensions).
  - Step 2 — AR setup (left: overlay + experience title + deploy toggle + wrangler status; middle: full-width `ar_plane_editor`; right: chroma hex + "What ships" summary + Publish).
- Removed the in-page gallery list, public URL, and registered-postcards section.
- Added `_render_library_dialog` (`@st.dialog("Library · Published postcards", width="large")`) listing `load_gallery_manifest()` entries with title/slug/aspect/alpha info, finalized-pair TIFF previews, download buttons, and remove action. Triggered by footer "Library" pill via `?library=1`.
- Added `_ar_step_header` + `_ar_step_placeholder` helpers for consistent step styling.
- Updated CSS `a:not(...)` selectors to whitelist `.pt-library-pill` and `.pt-brand-pill`.

### Brain folder sweep (this session)
- Audited the repo against `brain/`; documentation had been stale since Apr 12.
- Rewrote `project-overview.md`, `architecture.md`, `api-contract.md`.
- Appended Apr 13–19 decisions to `decisions.md`.
- Rebaselined `next-steps.md` (moved many P0/P1 items to Completed; added new P0/P1/P2).
- Added Apr 13–19 entries here.
- Corrections made during audit:
  - Postcard front is 1410×1875, not 1425×1875.
  - `compose_subject_on_background` and the layered image pipeline no longer exist.
  - `derive_layered_videos_from_master` and the master-then-split video flow no longer exist.
  - `outputs2/`, `PNG OUTPUTS/`, `SUBJECT *`, `BACKGROUND *`, `FINAL CONCEPT *` roots no longer exist.
  - `load_processed_front_base_preview` lives in `app.py`, not `design_library.py`.
  - `build_slogan_graphic_prompt` lives in `slogan_art.py`, not `prompts.py`.
  - `AR_OUTPUTS_DIR` is defined in `eightwall_publish.py`, not `utils.py`.
  - `AUDIO_OUTPUTS_DIR` is defined in `audio_pipeline.py`, not `utils.py`.
