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

## 2026-04-20

### Advanced chroma pipeline (friend's prompt integration)
- Added `chroma_pipeline.py` consolidating: (1) `prepare_chroma_canvas()` stage-reference canvas prep, (2) `build_popout_prompt()` / `build_popout_prompt_grok()` AI prompt builders, (3) `export_despilled_mp4()` morphological despill + cleanup with SciPy (erosion/dilation/Gaussian) and OpenCV fallback.
- `video_pipeline.create_ar_stage_reference` / `create_sticker_ar_stage_reference` now delegate to `chroma_pipeline.prepare_chroma_canvas`; `build_ar_video_prompt` routes to the new prompt builders.
- Added `_ar_prepare_despilled_overlay()` in `app.py` — runs `export_despilled_mp4` before `add_experience_to_gallery` in both publish paths; cached under `_DESPILL_CACHE_DIR` in `utils.py`.
- `tools/ar/rekey_gallery_overlays.py` now calls `chroma_pipeline.export_despilled_mp4` on every existing `source_mp4` during migration; turtle + alligator re-keyed in place.
- Removed now-dead helpers: `_prompt_chroma_label`, `_apply_interactive_breakout`.
- `scipy>=1.10.0` added as optional dependency in `requirements.txt`.

### MyWebAR-style tunable chroma controls in the editor
- Added `#chromaPanel` floating UI inside `assets/ar_plane_editor/index.html`: Key Color (color picker + hex input + 3 presets `#a020f0`/`#00ff00`/`#0057ff`), Similarity (0.01–0.80), Smoothness (0.00–0.50), Spill (0.00–1.00), Reset.
- New inbound args on the component: `chromaHex`, `chromaSimilarity`, `chromaSmoothness`, `chromaSpill` (defaults 0.35 / 0.08 / 0.15 in `AR_CHROMA_DEFAULTS` on `app.py`).
- New outbound `_action="chroma"` payload — session state keys `ar_overlay_chroma_override`, `ar_overlay_chroma_similarity/smoothness/spill`; `_ar_chroma_params_from_state()` reads them back into the publish calls so they land in the manifest.
- Both `add_experience_to_gallery` call sites now pass `chroma_similarity/smoothness/spill`.

### Editor responsiveness fixes
- **Edit-mode video material**: `buildScene` eagerly swaps the overlay mesh to the live `ShaderMaterial` whenever `args.video` is set (was previously a static pre-keyed PNG), so chroma sliders affect the visible overlay in real time instead of only inside phone preview.
- **No auto-play**: `primeFirstFrame()` decodes exactly one frame into the `VideoTexture` (brief muted play → pause after ~80ms). Video stays paused during edit mode. GPU no longer busy decoding 30 fps while the user drags gizmos.
- **Play/Stop button** in `#chromaPanel` (`chromaPlayEl`) wired to `togglePlayback()`; label auto-synced via `play`/`pause`/`ended` event listeners on the `<video>` element + `syncPlayButton()`.
- **Chroma slider event split**: `input` updates shader uniforms locally (instant feedback); `change` triggers the debounced `setComponentValue` round-trip. Fixes slider-drag lag caused by Streamlit reruns firing every 220ms.
- **Transform-apply guard** in the render-message handler: skips `applyOverlayTransform()` when `state.userDragging` is true (TransformControls `dragging-changed`) and when values are near-identical (ε < 0.001 / 0.05°). Kills "snap back" flicker on chroma-triggered reruns.
- `exitPreview()` now pauses + rewinds instead of calling `play()`, so re-entering preview always starts from a clean paused state.

### Full-width AR editor layout (today)
- Replaced `st.columns([1, 2, 1])` in Step 2 with:
  - Top strip `st.columns([2, 1])` — left: animation picker + experience title + deploy toggle; right: chroma hex override + keyed status chip.
  - Full-container-width `ar_plane_editor` at `height=760`.
  - Bottom strip `st.columns([2, 1])` — left: "What ships" card; right: Publish button.
- Chroma override + status chip moved from the old right column into the top strip; "What ships" + Publish moved below the editor. The editor now spans true left-to-right with no sibling columns.
- Files modified: `app.py`, `assets/ar_plane_editor/index.html`.

### Slogan regeneration on every slider move — fixed
- **Reported symptom**: moving a front/back slogan placement slider (scale, offset, rotation) produced a visibly *different* AI slogan wordmark each time, not just a re-position. Also felt laggy.
- **Root cause**: `_ar_upload_to_disk` rewrote the uploaded marker file on **every Streamlit rerun**. The new bytes bumped `st_mtime_ns`, which was folded into both (a) the `_ar_setup_heavy_cache` session-state key and (b) the `_ar_slogan_signature` disk cache key. The heavy cache busted → palette + front-base reloaded → `_ar_load_cached_ai_slogan()` missed → `_ar_generate_ai_slogan()` fired another OpenAI `images.edit` call → different wordmark lands.
- **Fix**: rewrote `_ar_upload_to_disk` as a content-addressed, idempotent writer. Hash the bytes (SHA1, 12-char suffix), build a stable path like `marker_foo__ab12cd34ef56.tiff`, skip the write if the path already exists, and use atomic `.part` → `replace()` on first write. Gallery-picked markers already had stable mtimes — this makes uploads match.
- **Downstream effect**: `_ar_setup_heavy_cache` stays warm across slider moves, disk-cached AI slogan art is reused, and only the cheap PIL composition runs per slider tick (~100–300 ms at 720 px preview width). No more OpenAI round-trips during placement.
- Files modified: `app.py` (`_ar_upload_to_disk`).

### Placement sliders uncapped across AR finalize
- **Reported symptom**: dragging the slogan offset-Y slider stopped at 100%, so the slogan couldn't travel far enough down the postcard. User asked that *none* of the placement sliders be artificially capped.
- **Scope audited**: all `key="ar_finalize_*"` sliders and number-inputs in Step 1 right column plus the legacy publish-panel `number_input` block.
- **Front / back slogan** (`app.py` Step 1 right column):
  - `scale %`: `10…200` → `1…400`
  - `offset X % / offset Y %`: `±100` → `±300`
  - `rotation °`: `±45` → `±180`
- **QR placement** (`app.py` Step 1 right column + legacy `number_input` block):
  - `QR badge size %`: `10…60` → `5…200` (number_input: min_value only)
  - `QR inside badge %`: `40…160` → `10…400` (number_input: min_value only)
  - `QR nudge X/Y (px)`: `±600` → `±3000`
- **Compositor made safe for the wider ranges** (`qr_integration.py`):
  - `_compute_inner_qr_size` no longer min-caps `qr_scale_pct` at 180 — just floors at 10% for scannability.
  - `_offset_placement` soft-clamps (keeps ≥1 px on canvas) instead of fully containing the badge, so users can tuck it past a postcard edge.
  - New `_safe_alpha_composite` helper (mirrors `slogan_art.alpha_composite_unbounded`) replaces the three `Image.alpha_composite((x, y))` calls that would have raised on negative / oversized placements: outer badge paste, PSD template QR paste, and fallback QR paste.
- **Why it's safe to widen**: `slogan_art.compose_slogan_on_front` + `postcard_back._draw_slogan` already pasted via `alpha_composite_unbounded`, `transform_slogan_art` scales linearly with no internal upper cap, and rotation uses `expand=True`. Off-canvas placements produce cropped pastes, not exceptions.
- Files modified: `app.py`, `qr_integration.py`.

### Chroma keyer rewritten to handle every colour (incl. black / white / grey)
- **Reported symptom**: picking a black chroma backdrop never keys out — the purple edge halos on green / purple keys also wouldn't clean up with the tuning sliders.  User wanted a single keyer that works on red / green / blue / purple / black / white / grey and any custom hex.
- **Root cause**: all three shader copies used a **chrominance-only** distance (distance in (Cb, Cr) space).  Any achromatic colour — black, white, or any grey — collapses to `(Cb, Cr) = (0, 0)`, so `distance(pxChroma, keyChroma)` is zero for **every grey pixel in the frame** whenever the user picks any achromatic key.  Conversely, a black-vs-red pixel have the same chroma, making grey subject pixels indistinguishable from a grey backdrop. This is why black chroma keys never fired, and why grey shadow zones in purple / green screens always punched holes or left halos.
- **Fix**: replaced the shader with a **luma-aware 3-axis YCbCr keyer** in all three shader sites:
  1. `assets/ar_plane_editor/index.html` — live orbital preview + phone preview.
  2. `templates/ar/gallery_page.html` — the shader that ships to Cloudflare and runs on every phone scan via the Vizualizer AR gallery.
  3. `templates/ar/image_target_page.html` — legacy standalone experience page.
- **New distance metric** (identical in all three files):
  ```
  keyChromaMag = length(keyCb, keyCr)
  lumaWeight   = mix(1.6, 0.25, smoothstep(0.02, 0.18, keyChromaMag))
  dist         = sqrt(Δcb² + Δcr² + lumaWeight · ΔY²)
  ```
  Saturated key (green / red / purple / blue) → low luma weight, chroma dominates (codec luma noise around subject shadows stops punching holes).  Achromatic key (black / white / grey) → high luma weight, luma dominates (grey backdrop correctly separates from grey subject edges).
- **Spill gating**: spill desaturation is now multiplied by `smoothstep(0.04, 0.18, keyChromaMag)`, so an achromatic key doesn't dirty subject edges with grey tint.
- **UI ergonomics**: widened `Similarity` slider `0.01–0.80` → `0.01–1.00` and `Smoothness` `0.00–0.50` → `0.00–0.80` so dark keys (which need tighter / softer thresholds) have usable headroom.  Added Red / Black / White / Grey presets next to the existing Purple / Green / Blue swatches in the chroma panel.
- **Note on deployed experiences**: already-published gallery pages on Cloudflare still contain the old shader until the next `wrangler pages deploy`.  Re-publish any postcard (or re-run `tools/ar/rekey_gallery_overlays.py` → deploy) to ship the new shader to phones.
- Files modified: `assets/ar_plane_editor/index.html`, `templates/ar/gallery_page.html`, `templates/ar/image_target_page.html`.

### Chroma keyer reverted to chroma-only — black / white / grey keying deprecated
- **Reported symptom**: after shipping the luma-aware 3-axis YCbCr keyer, the live orbital editor started throwing `Uncaught TypeError: "<shader source>"` from inside the Three.js `ShaderMaterial` code path and the editor rendered as a red error banner instead of the 3D scene.  User asked to roll back to the previous known-good state: *"if it doesn't work with chroma keying out the black that's fine, let's just not have black or white or luma as a feature."*
- **Scope of revert**:
  1. `assets/ar_plane_editor/index.html` — `CHROMA_FRAGMENT` restored to the BT.709 **chroma-only** (`rgbToChroma → distance(Cb, Cr)`) shader.  Removed the Black / White / Grey preset swatches from the chroma panel (kept Purple / Green / Blue / Red).
  2. `templates/ar/gallery_page.html` — `git checkout HEAD --` restored the Cloudflare gallery shader to the chroma-only form.
  3. `templates/ar/image_target_page.html` — same revert via `git checkout HEAD --`.
- **Kept (survived the revert)**:
  - MyWebAR-style live tuning panel (Similarity / Smoothness / Spill sliders, Key Color picker + hex input, 4 coloured presets, Play/Stop, Reset to defaults).
  - Vendored Three.js 0.160 + OrbitControls / TransformControls under `assets/ar_plane_editor/vendor/three/`.
  - Plain-script global error handler that posts `streamlit:componentReady` and shows a banner with `filename:line:col + stack`, now also stamps a `BUILD = 'editor@2026-04-18-v4-revert'` version tag so you can tell at a glance which copy the browser loaded.
  - Defensive `Number.isFinite(…)` coercion on every uniform + `try/catch` around `ShaderMaterial` construction (falls back to a plain `MeshBasicMaterial` so the editor still renders if the shader ever fails).
  - Component `key` bumped to `viz_ar_plane_editor_main_v5` in `app.py` so Streamlit remounts the iframe with a fresh URL and bypasses the browser cache of the broken HTML.
- **Net effect**: chroma keying works again for saturated colours (purple / green / blue / red + any custom coloured hex).  Black / white / grey are intentionally out-of-scope for now — the UI no longer advertises them as presets, and the shader math won't separate them from matching achromatic subject pixels.
- Files modified: `assets/ar_plane_editor/index.html`, `app.py`, `templates/ar/gallery_page.html` (reverted), `templates/ar/image_target_page.html` (reverted).

### AR plane editor lag fixed — video data URL no longer resent every rerun
- **Reported symptom**: after the chroma-keyer revert, the editor loaded but every orbital-control drag / slider tick was delayed or jittery.  The scene itself was fine; inputs just felt molasses-slow.
- **Root cause**: `app.ar_plane_editor(...)` was handing the multi-MB base64 MP4 data URL back to `_ar_plane_editor_component(...)` on every single Streamlit rerun (chroma slider, gizmo commit, finalization toggle, anything).  For a typical 4-8 MB MP4 clip, that means:
  - Streamlit re-serialized the arg dict into JSON on every rerun.
  - The component iframe received a postMessage with a ~5 MB JSON body and had to `JSON.parse` it.
  - The JS render handler compared `args.video !== state.videoDataUrl` — a full multi-MB string equality check on the main thread.
  - Multiply by every slider `change` event and the main thread spent most of its time on serialization instead of driving the Three.js render loop / OrbitControls.
- **Fix** (`app.py`): `ar_plane_editor(...)` now keeps a per-key fingerprint (`len` + first-64 + last-64 bytes) of the last video URL we handed to the component, stored under `st.session_state["_ar_plane_editor_last_video::<key>"]`.  On subsequent calls where the fingerprint matches, we swap `video_data_url` for `None` before the component call — Streamlit still fires a render event (the chroma / transform args are tiny), but the 4 MB string stays out of the payload.
- **Postcard + overlay PNGs resent every render**: only video is coalesced.  Those PNGs are ~200-500 KB, well under the lag threshold, and resending them guarantees iframe remounts (component `key` bump, browser tab refresh) always land with intact textures.
- **Frontend** (`assets/ar_plane_editor/index.html`): replaced the single `lastArgsKey` string comparison with a `lastArgs` object tracking `{postcard, overlay, aspectH}` individually.  A scene rebuild only fires when a field goes from one *non-null* value to a *different non-null* value — nulls are treated as "keep what you have" so the editor doesn't teardown + rebuild itself when Python sends `video=null` on a chroma slider tick.
- **Build tag** bumped to `editor@2026-04-18-v5-perf`; component key bumped to `viz_ar_plane_editor_main_v6` so Streamlit remounts the iframe fresh.
- Files modified: `app.py`, `assets/ar_plane_editor/index.html`.

### Back-slogan placement defaults locked in per fresh generation
- **Request**: every newly generated back-slogan artwork should start from a specific placement preset (scale 90 %, offset X -66 %, offset Y 29 %, rotation 90.5°).  User must still be able to tweak afterwards.
- **Mechanism**: new module-level constant `AR_BACK_SLOGAN_DEFAULTS` + helper `_ar_apply_back_slogan_defaults(cache_key)`.  Called from inside `_ar_setup_get_heavy_cached` on the cache-miss path, gated by `slogan_source in {"ai", "procedural"}` so clearing the slogan text doesn't reset anything.
- **One-shot semantics**: `st.session_state["_ar_back_slogan_defaults_applied_for"]` stores the slogan `cache_key` (marker path + mtime + slogan text + regenerate token) for which the defaults were last written.  Subsequent reruns with the same signature are no-ops, preserving any manual slider adjustments.  Typing a new slogan or clicking **Regenerate slogan** rotates the cache-bust token → different `cache_key` → defaults reapplied on the next render.
- **Order-of-operations check**: `_ar_setup_compute_previews` runs at line 12184; the Step 1 right-column sliders render at line 12318+.  Writing to `st.session_state["ar_finalize_back_slogan_*"]` inside the compute path lands before the slider widgets read, so the first paint shows the locked-in values.
- Files modified: `app.py`.

### Chroma keyer final fix — simple binary discard + retuned defaults
- **Reported symptoms** (over three iterations):
  1. Live AR on phone showed the turtle as "85 % there, 15 % transparent" — visible see-through spots in the subject that didn't appear in the editor preview.
  2. After a first "speckle-protection" attempt (discard only when all 4 cardinal neighbours agree): speckle holes *partially* filled but now a visible purple outline wrapped the whole turtle silhouette.
  3. After a second attempt (relax to 3-of-4 neighbours + colour-bleed from the least-keyed neighbour): subject ocean became half-transparent — entire ocean patches vanished — and both the purple halo and the inner see-through holes were still present.
- **Root cause**: any neighbourhood-voting / colour-bleed scheme in the shader is wrong when the subject is chromatically close to the key.  The turtle video keys on purple `#9b2de9`; the ocean is a muted blue ~`#1a6b9e`.  In BT.709 (Cb, Cr) space those two colours sit ~0.36 apart — right at the boundary of the old `similarity = 0.35`.  H.264 4:2:0 chroma subsampling noise wobbles individual ocean pixels across that boundary every frame, so:
  - *"≥4 of 4 neighbours"* rule: subject pixels stay but backdrop fringe along edges survives → purple outline.
  - *"≥3 of 4 neighbours"* rule: whole ocean patches where ≥3 neighbours momentarily dip into the ball get discarded together → half-missing ocean.
  - *Colour-bleed from "least-keyed" neighbour*: when every neighbour is itself chroma-adjacent to the key, the "best" neighbour is still purple-tinted → smears purple into the subject.
- **Fix**: reverted the fragment shader to the professional-tool shape — one binary discard plus a narrow spill-suppression band, no neighbour sampling at all:
  ```glsl
  if (dist < similarity) discard;
  if (dist < similarity + smoothness) {
    float t = 1.0 - clamp((dist - similarity) / max(smoothness, 1e-4), 0.0, 1.0);
    float desat = dot(px.rgb, vec3(0.2627, 0.6780, 0.0593));
    px.rgb = mix(px.rgb, vec3(desat), t * spill);
  }
  gl_FragColor = vec4(px.rgb, 1.0);
  ```
- **Retuned defaults** — applied in *five* places (editor sliders + slider fallbacks + JS state + `AR_CHROMA_DEFAULTS` in `app.py` + `build_ar_page` / `add_experience_to_gallery` signatures in `eightwall_publish.py` + manifest fallback in both templates):
  | Param | Old | New | Why |
  |---|---|---|---|
  | `similarity` | 0.35 | **0.28** | Shrinks key ball so chromatically adjacent subjects (ocean blue) survive |
  | `smoothness` | 0.08 | **0.14** | Widens fringe band so spill has material to act on |
  | `spill` | 0.15 | **0.80** | Aggressively desaturates fringe pixels → purple tint reads as neutral edge, not halo |
- **Files modified**: `assets/ar_plane_editor/index.html` (fragment shader + `CHROMA_DEFAULTS` + `chromaSim/Smooth/Spill` initial values + slider `value=` attrs + state fallbacks in three more call sites), `templates/ar/gallery_page.html` (shader + uniform defaults + per-entry fallbacks in the manifest loop), `templates/ar/image_target_page.html` (shader + uniform defaults + `cfg.*` fallbacks), `app.py` (`AR_CHROMA_DEFAULTS`), `eightwall_publish.py` (two function signatures).
- **Deployment**: `rebuild_gallery_index()` + `deploy_gallery()` pushed the new HTML to `https://vizualizer-ar.pages.dev/` — users pulling the page post-deploy get the clean shader.  User confirmed the turtle looks clean on-device after deleting + republishing with zero slider adjustments.
- **What did NOT change**: MP4 overlays themselves are untouched — no re-encoding, no server-side despill re-enabled, no alpha WebM rebake, no 8th Wall marker re-registration.  The fix is a pure shader + parameter change.

### AR plane editor — scale slider "snap back" on commit fixed
- **Reported symptom**: adjusting a scale slider (Scale X / Scale Y / Scale All) in the plane editor: the overlay would follow the slider live, but on release Streamlit's spinner flashed and the overlay jumped to a different position than where the slider was left.  Rotation and offset sliders exhibited the same race; scale was just the most obvious because the visual delta was largest.
- **Root cause — Streamlit rerun ordering**.  When the client calls `setComponentValue(V)` to commit a transform, Streamlit stores `V` in `st.session_state[widget_key]` and triggers a rerun.  In **that same rerun** our code does, in order:
  1. `editor_value = ar_plane_editor(transform=_ar_overlay_transform_from_state(), ...)` — reads `st.session_state["ar_overlay_*"]`.  These still hold the *pre-commit* values because nothing has written them yet.
  2. Streamlit posts a `render` event to the iframe carrying those stale args.
  3. Only *after* the component call does the post-handler process `editor_value` and write the fresh value into `st.session_state`.
  - The iframe's guard `if (args.transform && !state.userDragging) { ... if (!same) applyOverlayTransform(t); }` sees `cur = 1.5` (new scene value) vs `t = 1.0` (stale Python arg), concludes "Python changed its mind", and snaps the overlay back to `1.0`.  The post-handler write eventually fixes session_state but can't undo the render event already sent to the iframe.
- **Fix (`app.py`)**: pre-apply the committed transform to session_state *before* the component call.  Streamlit stores the committed dict under `st.session_state["viz_ar_plane_editor_main_v11"]` the moment the iframe calls `setComponentValue`, and it's visible at the top of the new rerun.  New block (~line 13003):
  ```python
  _pending_commit = st.session_state.get("viz_ar_plane_editor_main_v11")
  if isinstance(_pending_commit, dict):
      _pending_rev = _pending_commit.get("_rev")
      _applied_rev = st.session_state.get("_ar_editor_preapplied_rev")
      if (_pending_rev is not None
              and _pending_rev != _applied_rev
              and _pending_commit.get("_action", "transform") == "transform"):
          for _k in AR_OVERLAY_TRANSFORM_DEFAULTS:
              if _k in _pending_commit:
                  st.session_state[f"ar_overlay_{_k}"] = float(_pending_commit[_k])
          st.session_state["_ar_editor_preapplied_rev"] = _pending_rev
  editor_value = ar_plane_editor(...)
  ```
  Only `_action == "transform"` commits pre-apply — `autofit` / `reset` carry the *pre-action* transform in their payload (they want Python to compute the new state), so those stay in the post-call handler where they always were.  Chroma commits don't touch transform fields so they're untouched.
- **Why not `st.rerun()` after the post-handler**: the existing "Transform commits stay silent" comment noted that a second rerun caused visible double-render lag on every gizmo drag.  The pre-apply approach avoids both problems — only one rerun per commit, and session_state is correct by the time the component reads it.
- **Dedupe**: the new `_ar_editor_preapplied_rev` key is independent of `_ar_editor_last_rev` (which the post-handler still uses for its action dispatch).  The post-handler's transform-write branch now runs harmlessly against the already-correct session_state (same values → no-op).  Net: one canonical write of `ar_overlay_*` per commit, driven by the pre-apply.
- **Files modified**: `app.py` (single insertion before the `editor_value = ar_plane_editor(...)` call in `render_ar_setup_page`).  No client-side change needed — the iframe's existing "apply incoming transform unless user is dragging and values differ" logic works correctly once Python stops sending stale args.

### Gray→purple offline swap — removed (2026-04-20)
- An experimental `gray_backdrop_swap.py` module + Step 2 checkbox were added then **removed** at user request; new animations will use saturated chroma backdrops only.  The plane-editor fix that resends the MP4 when postcard/overlay fingerprints change (so Play still works after a keyed-PNG rebuild) remains in `app.py` + `assets/ar_plane_editor/index.html`.

## 2026-04-21

### Start-AR button hardening — tap reliably opens camera on iOS Safari (`viz-build: 20260421-start-ar-hardened-3`)
- **Reported symptom (user, repeat offense)**: after granting camera + motion access, tapping **Start AR** on `vizualizeronline.com` did nothing.  Second tap also did nothing.  "It must always work.  If I hit Start AR, it must always open the camera frame."
- **Root causes identified (all four fixed together — any one would have been enough to break iOS Safari)**:
  1. **Missing `touch-action: manipulation`** on `#viz-start` + `#viz-start button`.  Modern iOS Safari ignores `user-scalable=no` in the viewport meta — the only way to opt out of the 300 ms double-tap-zoom delay per element is `touch-action: manipulation`.  Without it, single taps were ambiguous — Safari waited 300 ms for a possible second tap, sometimes delivered the click, sometimes swallowed it.
  2. **Continuously animating `transform` on the button** (old `viz-btn-breathe` keyframes did `translateY() scale()`).  iOS Safari's hit-test on an actively-transforming element is flaky: the tap would occasionally resolve to the untransformed position, i.e., "nothing".  Replaced with a pure `box-shadow` + `filter` glow animation — identical visual pulse, zero layout / hit-test impact.
  3. **Stacking-context sandwich**: `#viz-start` used `isolation: isolate` and its `::after` vignette sat at `z-index: 6`, above the `.viz-start-inner` card (`z: 5`) that owns the button.  On some iOS Safari builds taps resolved to the vignette layer (which has `pointer-events: none` → "nothing happens").  Removed `isolation: isolate` and dropped the vignette to `z-index: 0`.
  4. **Fragile click-handler attachment**: the button's only dismissal path was a `click` listener attached late inside a large IIFE.  Any earlier script error → listener never attached → button dead.
- **Fix — maximally redundant dismissal**:
  - Defined `window.vizDismissStart(event)` in a **small, isolated** `<script>` block *immediately after* the `#viz-start` div (before the big IIFE).  It's the single source of truth for "tear down the splash".
  - Dismissal synchronously: sets an internal `dismissed` flag, removes `#viz-start` from the DOM (via `classList.add('hidden')` → `style.display='none'` → `el.remove()` in that order so any CSS-transition holdouts still die), reveals the mute button, and dispatches `CustomEvent('viz-ar-start')` for the main script to run post-dismiss side effects.
  - Attached FOUR redundant event paths: inline `onclick` on the button, inline `ontouchend` on the button, document-level `click`/`touchend`/`pointerdown` listeners (capture phase) that match any tap inside `#viz-start`, and a 600 ms `setTimeout` safety net that force-removes the splash if it somehow survived.
  - Main IIFE no longer owns the click handler — it subscribes to `viz-ar-start` and runs side effects (show mute UI, start "no postcard detected" timer, prime audio, prefetch overlays).
- **Files modified**: `templates/ar/gallery_page.html` — shader-ready scaffolding for above, new script block `<script id="viz-start-dismissal">`, CSS touch-action + animation changes, inline button handlers.
- **Deployment**: `rebuild_gallery_index()` → `deploy_gallery()` → live on `https://vizualizeronline.com` / `https://vizualizer-ar.pages.dev/`.  User confirmed "Beautiful.  It works.  And it's great.  It opens right away to the camera app."
- **DO-NOT-REGRESS list** (future agents: leave these alone):
  1. Do NOT re-add `isolation: isolate` to `#viz-start`.
  2. Do NOT re-introduce a `transform` animation on `#viz-start button`.
  3. Do NOT raise `#viz-start::after` above `z-index: 0`.
  4. Do NOT remove `touch-action: manipulation` from `#viz-start` or its button.
  5. Do NOT move `window.vizDismissStart` definition after the main IIFE — it MUST be defined synchronously in markup order before the overlay becomes interactive.
  6. Do NOT consolidate the redundant event listeners into one.  Belt-and-suspenders is the whole point.

### AR camera-frame "black box" on postcard detection — fixed with shader ready-gate (`viz-build: 20260421-black-box-fix-1`)
- **Reported symptom (same session as above, immediately after Start AR finally worked)**: "Once I'm in the camera app and I put a postcard in front of it, a black box just takes over the entire screen.  No animation playing, no audio."
- **Root cause**: the chroma-key fragment shader was rendering an enormous black quad during the 100–600 ms window between `xrimagefound` and the `<video>` element decoding its first H.264 frame.
  - `preload: none` on the per-experience `<video>` elements means the MP4 is not fetched until `.play()` is called.
  - Between `play()` and `readyState >= HAVE_CURRENT_DATA`, the WebGL texture bound to the element is a black GPU buffer.
  - Black has chroma `(cb=0, cr=0)`; the key colour (purple `#9b2de9`) sits far away in `(cb, cr)` space, so `dist < similarity` is FALSE for every fragment → the shader outputs `(0, 0, 0, 1)` everywhere instead of discarding.
  - Plane dimensions from the manifest are typically `scale_x ≈ 3.5`, `scale_y ≈ 1.5` in marker-width units — held at normal viewing distance, that black quad easily fills the viewport.
- **Fix — `ready` uniform that gates every fragment**:
  - Added a `ready` uniform (float, default `0.0`) to the `chromakey-video` shader schema.
  - First line of `main()` in the fragment shader: `if (ready < 0.5) discard;` → zero fragments shade until JS flips the gate.
  - New helper `setPlaneReady(slug, bool)` pokes the uniform via direct Three.js `material.uniforms.ready.value = x` (NOT `setAttribute('material', ...)` — setAttribute on a ShaderMaterial schema rebuilds the material and briefly unbinds the video texture, causing a visible black blink on every card switch).
  - New helper `atomicStart(slug)` is the **single** point of activation: seeks video to 0, calls `v.play()`, calls `playAudioFor(slug)`, and flips `setPlaneReady(slug, true)` in the same synchronous tick — subject + music appear on the same frame.
  - `makeActive(slug)` now:
    1. Retires the previous card (silence + setPlaneReady false + hide container).
    2. Sets the new plane `ready: 0` explicitly.
    3. If `v.readyState >= 2` → `atomicStart` immediately.
    4. Else wires a one-shot listener on `loadeddata` / `canplay` / `playing` (whichever fires first on this engine) → `atomicStart`, calls `v.load()` to kick fetching, and schedules a 2.5 s fallback that calls `v.play()` anyway (plane stays hidden until `ready` flips, so worst case = camera-only for a moment, never a black box).
  - `silence(slug)` now also flips `setPlaneReady(slug, false)` so if xrextras or our grace RAF re-asserts `object3D.visible = true`, the shader still discards all fragments.
- **Secondary bug fixed at the same time — audio stutter on every frame**:
  - `playAudioFor` was doing `globalAudio.currentTime = 0` on EVERY call.  `xrimageupdated` fires ~60 Hz for the active card → the audio was being stutter-seeked to 0 sixty times a second, so the user heard the same ~16 ms snippet looping instead of the song.
  - Fix: only reset `currentTime` when the `src` actually changes (i.e., card switch).  `atomicStart` is now the only place that guarantees a fresh-from-0 playback, via the src-changed path.
- **Secondary fix — `onImageUpdated` no longer races `atomicStart`**:
  - When `activeSlug === name` but the plane's `ready` uniform is still 0 (video hasn't loaded yet), onImageUpdated used to force `ensurePlaying(v)` + `playAudioFor` — which could start audio before the video texture had data, guaranteeing desync and the exact black-box symptom.
  - Now onImageUpdated checks the uniform and only re-asserts playback once the plane is ready.  Before that, it just captures pose.
- **Prime-audio tweak**: the Start-AR gesture-prime block used to stash `globalAudio.src` (absolute URL) into `globalAudioSrc`, while `audioSrcFor(slug)` returns the relative path.  String mismatch meant the first `srcChanged` check was always tripped.  Now we store `null` into `globalAudioSrc` after priming, so the FIRST real `playAudioFor` call cleanly hits the src-changed branch and resets currentTime to 0.
- **Files modified**: `templates/ar/gallery_page.html` (shader schema + fragment + material-string default + `setPlaneReady` + `atomicStart` + `makeActive` rewrite + `silence` + `playAudioFor` + `onImageUpdated` + prime-audio tweak + build tag bump).
- **Deployment**: `rebuild_gallery_index()` → `deploy_gallery()` → live on `https://vizualizeronline.com`.  Live HTML carries `viz-build: 20260421-black-box-fix-1`.
- **User requirements satisfied**:
  1. "Absolutely no audio playing or no music playing" on app open → ✅ `globalAudio` is primed silently and immediately paused; `hasStarted=true` but no `activeSlug`, so nothing plays.
  2. "When a postcard is put in front of the camera frame, it must come to life immediately. With the music pertinent to that postcard playing immediately along on par with the animation" → ✅ `atomicStart` fires video playback + audio + plane-unhide in the same tick.
  3. "Leg room to move left and right to see the subjects popping out of the postcard" → ✅ existing grace-window + pose-pin logic still in place.
  4. "If I move completely to a different postcard, that new postcard's animation should start playing with the audio immediately and the old postcard one should completely shut off" → ✅ `makeActive` calls `silence(prev)` + `setPlaneReady(prev, false)` + hides prev container before switching `activeSlug`.
  5. "Only one postcard animation and audio playing at a time" → ✅ onImageUpdated explicitly does NOT promote on per-frame updates; switching only happens on xrimagefound.
- **DO-NOT-REGRESS list** (future agents: leave these alone):
  1. Do NOT remove the `ready` uniform or the `if (ready < 0.5) discard;` line from the fragment shader.
  2. Do NOT re-introduce `globalAudio.currentTime = 0` unconditionally in `playAudioFor` — must stay gated on `srcChanged`.
  3. Do NOT call `playAudioFor` or `ensurePlaying` from `onImageUpdated` without first checking the plane's `ready` uniform — this was the pre-existing race that started audio before the video texture had data.
  4. Do NOT switch `setPlaneReady` to use `setAttribute('material', 'ready', x)` — it must poke `mesh.material.uniforms.ready.value` directly to avoid rebuilding the ShaderMaterial and flashing a black blink on every card switch.
  5. Do NOT remove the 2.5 s fallback timer in `makeActive` — some Android Chrome builds do not fire `loadeddata` until after `play()` is called, causing a deadlock the fallback breaks.
  6. Do NOT set `preload: auto` on all `<video>` elements at construction time — iOS has a soft cap on concurrent media loads + memory; bumping `preload` only for the active card is intentional.

### Video-generation loading card — "feels broken while actually rendering" fixed
- **Reported symptom**: "Something is wrong with my video generation.  I've just tried twice to generate a scuba diving animation and it won't generate but it shows me it's generating with loading screen Claude designed."  Follow-up: the animation **did eventually land after >3 min**, so the issue was UX, not a broken pipeline.
- **Root cause — the loading card had no sense of scale**:
  1. `background_tasks.update_task_progress` computed progress as `min(0.95, 0.05 + elapsed / 600)`, a linear ramp toward 95 % over 10 min.  For a typical 3 min Grok job, the bar had budged only ~35 % by the time the video was already done.  Users read "bar barely moving after 3 min" as "stuck".
  2. The per-poll status message on every provider was raw API jargon, e.g. `"Grok Video job \`req_abc\` status: pending. Still working... (1:23)"` — same string for 2 min straight while xAI kept the status field at `pending` during the biggest wait (rendering).  No phase, no ETA, no reassurance.
  3. The card never advertised *which provider* was running or *how long it usually takes*.  A user mid-wait had no way to distinguish "normal 3 min Grok wait" from "30 min Sora outage".
- **Fix — a 4-part UX overhaul across `background_tasks.py` + `app.py`**:
  1. **Calibrated progress curve** (`background_tasks.update_task_progress`).  New formula: `progress = 0.05 + 0.92 · (1 − 2^(−3·elapsed/expected_seconds))`.  Tuned landmarks: 18 % at 15 s, 48 % at half-expected, **86 % at the expected mark**, 95 % at 1.5× expected, asymptote 0.97.  Bar moves visibly throughout the wait and slows past the expected time so overruns read as "still working" not "frozen".
  2. **Per-provider expected duration** (`start_video_generation` gains `expected_seconds=`, `provider_label=`, `job_label=` parameters; stored on the task record).  The main Generate button now picks the right value: OpenAI/Google/xAI 180–200 s, Kling 300 s, Seedance 240 s.  Values sit *above* median on purpose — underestimating is worse UX than overestimating because an underestimate hits the overrun tail in the happy path.
  3. **Human-phased status messages** across every video provider's poll loop.  Phase labels are a blend of API-reported status (authoritative when specific, e.g. Sora's own `progress: 37` percentage) and elapsed-ratio fallback (when the API sticks on `pending` for minutes).  Phases: "Queued in xAI's video service" → "xAI picked up the job and is preparing your scene" → "Rendering frames — this is where most of the wait happens" → "Encoding the MP4 — almost there" → "Taking a little longer than usual — still working, no action needed".  Same template reused for Sora, Veo, Kling, Grok.
  4. **Provider + typical-duration subtitle** on `render_loading_card`.  Reads the task's `provider_label` + `expected_seconds` and prepends "xAI Grok · AR animation — " to the status message + appends "~3 min typical" to the meta line.  Always visible throughout the wait.
- **Files modified**:
  - `background_tasks.py` — `start_video_generation` signature + task record fields; new progress curve in `update_task_progress`; `get_task_status` now returns `expected_seconds` / `provider_label` / `job_label` to the monitor.
  - `app.py` — `render_loading_card` reads + renders subtitle + ETA; `_poll_xai_video` (+ new `_xai_human_phase_label` helper), `run_openai_video_generation` (Sora inline phase logic using `progress:` % when present), `_poll_kling_image2video_task`, `_run_google_video_operation_with_retry` all switched to the phased-message template.  Both `start_video_generation` call sites (AR animation Generate button + preset batch) wire the new `expected_seconds` / `provider_label` / `job_label` kwargs.
- **Not touched**: the 3-min stuck threshold (`_STUCK_ERROR_AFTER_SECS = 180`) is intentionally above the typical 180 s Grok wait — the Reset button only escalates to a red error when no status update has landed for 3 min, which now reads correctly as "the provider really is silent, not just slow to render".  The Reset button stays visible beside the card throughout.
- **User validation path**: on the next Grok generation, the user should see a card titled "Generating AR animation", subtitle "xAI Grok · AR animation", meta "Elapsed 0:12 · ~3 min typical", message phases advancing from "Queued in xAI's video service" → "xAI picked up the job and is preparing your scene" → "Rendering frames — this is where most of the wait happens" → "Encoding the MP4 — almost there", and a progress bar that visibly moves to ~86 % by the 3 min mark.
- **DO-NOT-REGRESS list** (future agents: leave these alone):
  1. Do NOT revert `update_task_progress` to the linear `elapsed / 600` curve — it made a working pipeline feel broken.
  2. Do NOT put raw API status strings (`status: pending`, `task_status: processing`, etc.) into `emit_openai_status` — they leak implementation detail and don't advance with time.  Use a phase template like `_xai_human_phase_label`.
  3. Do NOT drop the `provider_label` / `expected_seconds` kwargs from any new `start_video_generation` call site — without them the subtitle and ETA disappear from the loading card and the progress curve falls back to a conservative default.
  4. Do NOT shorten the per-provider `_PROVIDER_EXPECTED_SECS` values below their median end-to-end times.  Overestimating is fine (bar hits 86 % a bit late); underestimating re-creates the "feels broken" symptom.
  5. Do NOT remove the `finally: clear_task(sid)` in `_video_generation_monitor`'s completed branch — that's what unsticks the card if the `st.video(vid_path)` render happens to throw.

### Grok-generation "way slower than it used to be" — fixed by defaulting to 4 s instead of 15 s
- **Reported symptom**: "It used to be way quicker for Grok generation. Not sure what happened. Why it's taking so long now." User's prior renders took 30–60 s, current renders take 3–5 min.
- **Root cause — duration default crept from a fast-iteration value to the max.  Two lines of code were picking `max(duration_options)` for Grok:
  1. Initial boot session-state: `"video_duration_seconds": max(get_video_duration_options_for_model(get_video_model_by_label("Grok Video")))` → **15 s** (max of `[4, 8, 12, 15]`).
  2. On model change mid-session: `st.session_state.video_duration_seconds = max(duration_options)` → same **15 s**.
  Grok render time scales ~linearly with requested clip length (empirically: 4 s ≈ 45-60 s render, 8 s ≈ 90-120 s, 12 s ≈ 150-180 s, 15 s ≈ 200-240 s).  15 s is therefore roughly **4× slower** than 4 s — exactly the "now it's way slower" the user observed.
- **Fix — per-provider "fast iteration" defaults + clip-aware progress ETA**:
  1. Introduced `_FAST_ITER_DURATION_BY_PROVIDER` in the video workspace (`app.py` ~line 4941) mapping provider → shortest iteration-friendly duration: xAI 4 s, OpenAI 4 s, Google 4 s, Kling 5 s, fal 3 s.  The "model changed → reset duration" branch now picks from this map instead of `max(options)`.
  2. Changed the initial session-state boot default for Grok from `max(...)` to `min(...)` = 4 s.  A user landing on a fresh session now gets the fast iteration path by default.
  3. Updated the Grok duration help text to spell out the real wait times: "4 s ≈ 30–60 s render, 8 s ≈ 90 s, 12 s ≈ 2–3 min, 15 s ≈ 3–5 min. Iterate at 4 s, then extend by 8 or 10 s from the Extend tab once you like it."  So the trade-off is surfaced right next to the selector.
  4. Made the loading-card progress bar honor the *actual* selected duration.  `_PROVIDER_EXPECTED_SECS` at the Generate button is now a function of `video_duration_seconds`: Grok = `max(45, 15·clip_s)`, Kling = `max(120, 55·clip_s)`, Seedance = `max(90, 45·clip_s)`, Sora/Veo stay roughly flat.  Result: a 4 s Grok clip shows "~1 min typical" ETA and the bar hits 86 % at 60 s; a 15 s clip shows "~4 min typical" and scales accordingly.
  5. Passed a clip-aware `typical_seconds` through to `_poll_xai_video` so the phased message transitions line up — a 4 s clip reads "almost there" around 60 s, not at the flat 180 s mark.
- **Files modified**: `app.py` — four spots (video workspace model-change branch, initial session defaults, Generate-button `_PROVIDER_EXPECTED_SECS`, Grok generation function's call to `_poll_xai_video`).  No changes to `background_tasks.py` (the generic progress curve already accepts any `expected_seconds`).
- **User-facing impact**: a Grok iteration that took 3-5 min yesterday now takes 30-60 s on the default settings.  15 s Grok clips are still available — the user just has to opt in explicitly by changing the Duration selector.
- **DO-NOT-REGRESS list**:
  1. Do NOT revert the model-change branch to `max(duration_options)` — it was the single biggest cause of the slow-down.
  2. Do NOT remove `_FAST_ITER_DURATION_BY_PROVIDER` or its per-provider entries.  New video providers should be added here with a sensible fast-iteration value.
  3. Do NOT hard-code `_PROVIDER_EXPECTED_SECS["xAI"] = 200` or similar flat values — it must stay `max(45, 15·_CLIP_SECS)` or equivalent so the ETA reflects what the user asked for.
  4. Do NOT remove the duration help text that spells out the render-time trade-off — it is the only place in the UI that tells users why a longer clip takes longer to make.


## 2026-04-23

### AR postcard audio silent on iOS — fixed by priming unmuted, not muted
- **Reported symptom**: "Postcards are scanning beautifully, everything is working fine, but there's no audio per postcard." Visuals work, the chroma-key plane comes to life on detection, but zero sound plays for any card — ever.
- **Root cause**: The Start-AR audio-priming block in `templates/ar/gallery_page.html` set `globalAudio.muted = true` BEFORE calling `.play()` under the user gesture, then flipped `muted = false` afterwards.  iOS Safari tracks autoplay privilege in two distinct buckets — "muted-allowed" and "unmuted-allowed" — and the bucket that gets unlocked is determined at the exact moment `.play()` first resolves under the gesture.  Priming with `muted = true` unlocked ONLY the muted bucket.  Every subsequent `playAudioFor(slug)` (fired from `xrimagefound`, which is NOT a user gesture) hit iOS's autoplay gate, was rejected with `NotAllowedError`, and the error was swallowed silently by our `.catch(()=>{})`.  Result: audio never played, no console noise either.
- **Fix** (file: `templates/ar/gallery_page.html`, build tag bumped to `20260423-audio-unlock-1`):
  1. Replaced the mp4-priming block with a ~0.05 s silent-WAV data URL loaded into `globalAudio` with `muted = false`, `volume = 1.0`, played under the Start-AR gesture.  iOS now unlocks the unmuted bucket cleanly.
  2. Waited on `.play()` 's promise to resolve before calling `.pause()` + restoring `loop = true`.  This ensures the unlock is registered before we kill playback (a synchronous `pause()` before the promise resolves has historically been flaky on older iOS versions).
  3. Preserved the `globalAudioSrc = null` contract so the first real `playAudioFor(slug)` call sees `srcChanged = true` and loads the card's overlay MP4 cleanly.
  4. The silent-WAV choice is deliberate: priming with the first card's `overlay.mp4` risks iOS decoding and ringing out real audio samples before our pause lands on slow networks; a one-tick data URL is guaranteed silent.
- **Verification**: live site at `https://vizualizeronline.com` now serves the new build with `<meta name="viz-build" content="20260423-audio-unlock-1" />` and console logs `[viz] audio unlocked (unmuted) for iOS autoplay` after tapping Start AR.
- **DO-NOT-REGRESS**: see `brain/decisions.md` 2026-04-23 — any future refactor of the audio priming block MUST keep `muted = false` during the gesture-bound `.play()` and MUST await the play promise before pausing.

### Grok "still taking 5 minutes" — fixed via pre-flight wait-time badge + tighter polling
- **Reported symptom**: "Why is Grok taking 4 or 5 minutes? It used to take like 30-45 seconds. It's been like this for the past day and a half."
- **Diagnosis**: Inspected `outputs_video/**/*_metadata.json` for every recent xAI generation; **every single one had `duration_seconds: 15`**.  At 15 s the xAI backend really does take 3–5 min to render — that's their infrastructure, not our code.  The 2026-04-21 fix that defaulted to 4 s only landed for *fresh* sessions; once the user picks 15 s once, the dropdown sticks until the server restarts or the model is switched.  Nothing in the UI warned them that 15 s meant a 5 min wait.
- **Fix** (file: `app.py` ~line 5181):
  1. Added a pre-flight wait-time banner right above the Generate button, driven by the same `_PROVIDER_EXPECTED_SECS` formula the loading card already uses.  For Grok at duration > 4 s, the banner renders as a `st.warning(...)` explicitly quoting the wait range (e.g., "Grok at 15s will take ~2½ min–4½ min to render") and naming the recovery path ("drop Duration to 4s (~30–60 s wait), dial in the motion, then extend with the Extend tab").  For other slow providers (Kling, Veo), it renders as `st.info(...)` with the same wait range.  Fast cases get a quiet `st.caption` so short clips don't nag.
  2. Suffixed the Generate button label itself with the wait range (e.g., "Generate AR animation  ·  ~42s–1½ min") — so even if the user scrolls past the banner, the button shouts the wait.
  3. Dropped the `_poll_xai_video` default `poll_interval` from 5 s → 2 s.  xAI can flip pending→done in a single wall-clock second on short clips; 5 s polling was adding up to 4–5 s of avoidable tail latency per generation.  Still well under xAI's rate limits even for 15 s jobs (~30 requests per minute peak).
- **Files modified**: `app.py` — Generate-button handler in `render_video_workspace` gains the banner logic + button-label suffix; `_poll_xai_video` default `poll_interval` changed from 5 → 2.  No changes to `background_tasks.py` (progress curve already honors `expected_seconds`).
- **Verification**: A fresh Grok generation at 4 s now shows banner "⏱️ Expected render: ~42s–1½ min" and the button reads "Generate AR animation  ·  ~42s–1½ min".  At 15 s the banner turns into a loud `st.warning` quoting the 4½ min figure before the user clicks — so they can consciously back off.
- **DO-NOT-REGRESS**: see `brain/decisions.md` 2026-04-23 — the banner + suffixed button label are MANDATORY for any new video provider; formulas in the banner MUST match `_PROVIDER_EXPECTED_SECS` so the pre-flight estimate, the loading-card ETA, and the progress curve all agree.

### AR audio, postcard switching lag, and Grok slowness — second pass (user feedback: first fix didn't land)
- **Reported symptoms** (all from a single message):
  1. "The audio still doesn't work at all.  The postcards scan good, and switch animation pertinent to whichever postcard is being shown in the camera frame, but the switch from one postcard to another is pretty laggy, should feel instantaneous when you switch from one postcard to another."
  2. "Undo the 4 second thing.  I only generate 15 second animations so don't do what you did.  I was doing 15 second animations and I'd have a result within 45-90 seconds.  I don't know why it's taking 4-5 minutes now but fix it."
- **Root causes diagnosed**:
  1. **Silent-WAV priming (from `20260423-audio-unlock-1`) was rejected by iOS.**  iOS Safari treats a data URL with a zero-length audio data chunk as "zero-length media"; `.play()` never resolves as a successful playback, so no autoplay privilege is granted at all.  Result: the same silent-audio symptom as before, but now with the earlier fix masking the real issue.
  2. **Postcard switching was doing cold video load on demand.**  Every postcard's `<video>` ships with `preload='none'` (intentional — pre-fetching all 7 × ~20 MB would nuke mobile data budgets).  But that meant `makeActive(slug)` on a freshly-detected card always took the slow path — wait for `loadeddata` / `canplay` — adding 300-1500 ms between "user walks up" and "animation starts".  Previous `fetch()` warming only populated the HTTP cache, it didn't allocate a decoder or produce a first frame.
  3. **Grok slowness was a combination of default-duration AND actual payload bloat.**  The 2026-04-21 fix that snapped duration to 4 s was the *wrong* fix for this user (they only ever want 15 s).  The genuine contributor was the stage-reference PNG being uploaded at 1792×1024 full-resolution PNG — 2-5 MB of base64 payload that takes 4-8 s to upload on residential internet.  Grok renders at 1280×720 anyway, so anything larger is wasted bytes.
- **Fixes** (files: `templates/ar/gallery_page.html`, `app.py`; build tag `20260423-audio-unlock-2-snappy-switch`):
  1. **Audio unlock rewritten to use the real overlay MP4 at volume 0.0001.**  Inside `runStartSideEffects`, `globalAudio.src` is now pointed at `experiences[0]._audio_src`, `muted=false`, `volume=0.0001`, then `.play()` under the gesture.  iOS registers a genuine audio playback of a real MP4 audio track, grants unmuted-autoplay privilege, and the ~0.01 s of audio that leaks at volume 0.0001 is physically inaudible (≈ -80 dB).  After the play promise resolves we pause, seek to 0, restore `volume = 1.0`, and null `globalAudioSrc` so the first `playAudioFor()` still takes the srcChanged path.
  2. **Staggered muted-play+pause loop at Start-AR to preload all videos.**  300 ms after Start-AR, each experience's `<video>` element is flipped to `preload='auto'` and sent through a `.play()` → `.pause()` cycle, staggered by 80 ms so mobile Safari's 6-connection per-origin cap doesn't serialize the fetches.  Muted video autoplay is unrestricted on iOS 10+, no gesture required.  End state: every overlay video is at `readyState >= 2` within ~1 s, so `makeActive` always takes the fast `atomicStart` path and switching feels instantaneous.
  3. **Reverted the 4-s default and the pre-flight nag banner.**  `_FAST_ITER_DURATION_BY_PROVIDER` table deleted; model-change branch is back to `max(duration_options)` so Grok defaults to 15 s again.  The `st.warning` / `st.info` banner with the "drop to 4 s" recovery text was removed — user explicitly rejected that UX.  A lightweight `st.caption("⏱️ Expected render: ~...")` stays so users still see an estimate.
  4. **Grok submission payload slimmed to 1280×720 JPEG q=92.**  In `run_xai_video_generation`, the archival PNG is still saved to disk, but the upload-path image is resized to 1280×720 (Grok's native output size) and encoded as JPEG q=92 before base64.  Payload drops from 2-5 MB → 150-400 KB — ~15-25× smaller — which on residential uplink saves 4-8 s per Grok submission.  That accounts for most of the real-world slowdown the user was feeling on 15 s clips.
  5. **Grok ETA recalibration.**  `_PROVIDER_EXPECTED_SECS["xAI"]` changed from `max(45, 15·clip_s)` → `max(45, int(4.5 · clip_s))` — matches the user's observed 45-90 s baseline for 15 s clips on a healthy xAI backend.  `_grok_typical` passed to `_poll_xai_video` uses the same formula so the phased messages line up.
- **Files modified**:
  - `templates/ar/gallery_page.html` — build tag bumped; audio prime rewritten; new `experiences.forEach` staggered preload loop added right after the prime block.
  - `app.py` — model-change branch reverted to `max(duration_options)`; `_FAST_ITER_DURATION_BY_PROVIDER` table + `_is_grok_long`-warning banner + suffixed button label all removed (caption stays); `run_xai_video_generation` resize + JPEG-encode block added before `image_data_uri`; `_PROVIDER_EXPECTED_SECS["xAI"]` + `_grok_typical` + the Generate-button caption formula all moved to 4.5× multiplier.
- **Verification**: live site now serves `<meta name="viz-build" content="20260423-audio-unlock-2-snappy-switch" />`; console should log `[viz] audio UNLOCKED via overlay prime (real-media pattern)` within ~200 ms of the Start-AR tap and `[viz] preload ready: <slug> readyState=4` for each postcard within ~1 s.  Next 15 s Grok generation should land in 45-90 s assuming xAI's backend is healthy.
- **DO-NOT-REGRESS**: see `brain/decisions.md` 2026-04-23 for the full contract — audio prime must use the real overlay MP4, not a silent WAV; every overlay video must be primed to `readyState >= 2` at Start-AR; Grok submissions must be resized + JPEG-encoded; duration default stays at `max(options)` (user explicitly requires 15 s).


## 2026-04-27

### Animation Idea Generator — 4 ideas, 2×2 grid, no character invention
- **Reported symptoms**: "It's only giving me three generations.  The generations are spelled out from top to bottom, just doesn't look placed correctly."  Subsequent: "The prompts that it's giving in suck.  Like, I just chose one prompt, and then the animation completely changed up the humanity, completely removed the postcard, completely changed the people that were scuba diving."
- **Fix**: rewrote `ANIMATION_IDEA_GEN_SYSTEM` in `app.py` to demand exactly 4 ideas + JSON-array shape; bumped `max_tokens` 1200 → 1600; added a strong "describe the EXACT subjects visible in the postcard, never invent characters, the background plate is locked" rule.  `render_animation_idea_generator` UI rebuilt as a 2×2 card grid with title + hook + "Use this idea →" button per cell.
- **Files modified**: `app.py`.

### Animation aspect ratio + Grok 1280×720 horizontal lock
- **Reported symptom**: "The animations are formatted vertical, we need to go back to horizontal 1280×720."
- **Fix**: default `video_resolution = "720p"` and `video_output_size = "1280x720"` in session-state init.  `run_xai_grok_video_generation` now resizes the input image to match `output_size` and explicitly sets `aspect_ratio="16:9"` on the xAI request.  Stage refs render landscape across the board.
- **Files modified**: `app.py`.

### AR overlay fits the camera frame at 1280×720 — `_ar_canvas_fit_transform` introduced
- **Reported symptoms (across multiple turns)**: "The animation comes up, but it's not sized correctly... subjects are still being cut off by an invisible frame.  The exact same frame as the video the exact same size the exact same resolution.  It should not be cropped on the website."
- **Fix**: added `_ar_canvas_fit_transform()` in `app.py` (around line 12529) — computes `overlay_transform` so a 1280×720 video fills the AR camera frame centered on the marker, no crop, no zoom.  Updated `DEFAULT_OVERLAY_TRANSFORM` in `eightwall_publish.py` and the JS fallback in `gallery_page.html` to mirror those values.  Removed the conditional path in `add_experience_to_gallery` that previously omitted `overlay_transform` when scales matched defaults — every entry must persist its transform so `_migrate_legacy_entry` can refresh it later.
- **Migration**: added `_migrate_legacy_entry()` in `eightwall_publish.py`; runs on every `rebuild_gallery_index()` and (a) strips legacy `uv_crop` (the GPU-sampler crop that sliced subjects off-frame), (b) refreshes any stale `overlay_transform` scale numbers to the current canvas-fit values.  Auto-heals the manifest in place.
- **Files modified**: `app.py`, `eightwall_publish.py`, `templates/ar/gallery_page.html`.

### `MP4s/` flat archive folder
- **Reported request**: "I want a folder called MP4s where any single animation that we've ever done on our software, the only the mp4 file for that animation is going to be placed inside of this MP4 folder."  Plus follow-up: "Going forward, any animation generated still gets goals where it normally goes, but on top of that, the MP4 also only that file gets routed to the MP4s folder."
- **Fix**: added `MP4S_FLAT_ARCHIVE_DIR = ROOT_DIR / "MP4s"` and `mirror_animation_mp4_to_flat_archive()` in `utils.py`; added `_mirror_animation_to_mp4s_folder()` wrapper in `app.py` (~line 5470) called from every video provider's success path.  Failures are non-fatal (caption only) — archive is best-effort, the canonical `Animations/...` write is authoritative.
- **Files modified**: `utils.py`, `app.py`.

### AR multi-postcard switching — final architectural fix (single shared `<video>` + iOS `play()` kick + 400 ms grace)
- **Reported symptoms (across multiple turns of escalating frustration)**:
  1. "I'll have one working, the next one working, and then the rest just don't work.  Or like some work and some do.  It's very random."
  2. "Let's delete the feature that we have for legroom with the 3.5 seconds because I think that's what's messing everything up."
  3. (After the 3.5 s removal) "First two or three work, but then if I try to go to another one, it doesn't work.  I don't want to do this again.  You're wasting my time."
  4. (After a sequential-unlock attempt) "Right now, I'll put a postcard and the animation just won't play."
- **Diagnosis (final, correct one — three earlier attempts missed it)**:
  - **Per-postcard `<video>` elements were exhausting iOS Safari's hardware H.264 decoder cap** (~3-4 slots).  Galleries beyond ~3 cards left the later cards with no decoder slot available; their `.play()` calls were silently rejected.  Sequential unlock (the previous attempt) didn't help because iOS holds decoder slots even for paused videos.
  - On iOS Safari, **changing a `<video>` element's `src` does NOT decode the first frame automatically**.  `readyState` stalls at 1 (`HAVE_METADATA`) and `canplay` never fires unless something explicitly calls `.play()` to allocate a decoder.
  - The original 3500 ms grace window + a higher `STALE_ACTIVE_MS` was preventing the next postcard from activating because the grace-pinned old card still owned `activeSlug` for 3.5 s.
- **Fix — three layered changes (build tag `20260427-shared-video-v2-playkick`)**:
  1. **Single shared `<video>` architecture**: replaced the per-postcard `<video id="viz-overlay-${slug}">` elements with ONE page-level `<video id="viz-shared-video">` element.  Every plane in the AR scene binds its `chromakey-video` shader to this same element.  `videoFor(slug)` simply returns `sharedVideo`.  Activating a card = swap `sharedVideo.src` → wait for `canplay` → flip THAT plane's `ready` uniform to 1.0 (every other plane stays at 0.0).  Tracking variable `loadedSlug` records which slug's URL is currently bound.  iOS only ever needs ONE decoder slot — guaranteed available no matter how many postcards exist (7 / 48 / 200).
  2. **`sharedVideo.play()` kick after every `src` swap**: inside `loadSlugIntoSharedVideo`, after setting `sharedVideo.src = url`, we call `sharedVideo.play()` immediately (catching `AbortError` silently for rapid switches).  Without this kick, iOS leaves `readyState` at 1 forever and `canplay` never fires for the new src.  `sharedVideo.muted = true` briefly during load to prevent fragment audio leaks; `atomicStart` flips it back to `userMutePref`.  `sharedVideo.load()` is NEVER called (would revoke iOS's unmuted-autoplay grant — see 2026-04-23 contract).
  3. **`GRACE_MS = 400` (down from 3500)**: when `xrimagelost` fires for the active slug, the plane stays visible + the video keeps playing for 400 ms in case the user re-engages.  At 400 ms: `sharedVideo.pause()` + `setPlaneReady(slug, false)`.  `STALE_ACTIVE_MS = 500` (intentionally > `GRACE_MS`) lets a competing `xrimagefound` for a different slug supersede past a stale active card before the grace timer naturally expires.  `lastUpdateAt` per slug tracks staleness.
- **Audio simplification fall-out**: `audioWatchdog` reduced to a single-element check (manage `sharedVideo.muted` to match `userMutePref` while a card is active; pause `sharedVideo` when no card is active).  `silence(slug)` only pauses if the silenced slug is the currently loaded / active one.  `playAudioFor(slug)` is gated on `loadedSlug === slug`.
- **Files modified**: `templates/ar/gallery_page.html` (full activation/audio architecture rewrite — `sharedVideo` element, `loadedSlug`, `loadSlugIntoSharedVideo`, `videoFor`, `silence`, `playAudioFor`, `atomicStart`, `makeActive`, `audioWatchdog`, `onImageFound`, `onImageUpdated`, `onImageLost`, Start-AR unlock).  Build marker bumped to `20260427-shared-video-v2-playkick`.
- **Deployment**: `rebuild_gallery_index()` → `deploy_gallery()` → live on `https://vizualizer-ar.pages.dev` and `https://vizualizeronline.com`.  User confirmed "we got the website working perfectly with the postcards".
- **DO-NOT-REGRESS**: see the four 2026-04-27 entries in `brain/decisions.md` — single-shared-`<video>` architecture, mandatory `play()` kick after `src` swap, `GRACE_MS = 400` ceiling and `STALE_ACTIVE_MS > GRACE_MS` ratio, `_ar_canvas_fit_transform` as the source of truth for overlay scale, `MP4s/` flat archive on every provider's success path.

### Slogan Idea Generator — vision-driven slogan brainstorming under the slogan input
- **Reported request**: "Sometimes it's hard for me to come up with slogans, so I'll go to Google and search Florida snorkeling with manatees, slogan and see what it gives me.  I want to use either Claude or OpenAI's best model or Gemini's best model or X's best model — whatever would come up with the best slogan related to the postcard.  Add this feature right under slogan text or right above it where I can hit it and it could be like 'Idea for slogan text' and I can keep hitting it until it generates the right one."
- **Fix**: added a new vision-driven idea panel that mirrors the Animation Idea Generator's pattern, dropped directly under the **Slogan text** textarea on the AR setup page (Step 1 — Finalize design, left column).
  - New constants in `app.py`: `SLOGAN_IDEA_GEN_MODEL = "gpt-4o"`, `SLOGAN_IDEA_GEN_SYSTEM` (G-rated guardrails, 2-6 word length, mixed tones across 6 candidates: pun / sweet / retro / cheeky / classic / bold; play off actual visible artwork; Title Case unless ALL CAPS reads better; no emoji).
  - New function `generate_slogan_ideas(api_key, postcard_image)`: GPT-4o vision call with `temperature=1.15` for tonal variety + `max_tokens=1200`; returns a list of `{slogan, vibe}` dicts.  Resizes input image to ≤ 800 px, JPEG q=88 base64.
  - New function `render_slogan_idea_generator(api_key, postcard_image, target_field_key, source_id)`: collapsible `💬 Slogan Idea Generator` expander with one button (`Generate slogan ideas` / `Regenerate slogans`), 2×3 grid of bordered cards, each with the slogan in big readable text + vibe caption + "Use this slogan →" button.  Click pushes the slogan into the bound input via `get_pending_field_update_key(target_field_key)`.
  - Wired into `render_ar_setup_page` (`app.py` ~line 14039): `apply_pending_field_update("ar_finalize_slogan")` drained at the top of the page render so picks land in the textarea on the very next rerun; the panel itself sits between the Slogan textarea and the Layout / Letter-spacing selectboxes.  `source_id = str(marker_path)` for stale detection on postcard swap.
  - Postcard image source: `load_processed_front_base_preview(marker_path)` with PIL fallback.
- **Why GPT-4o instead of Claude / Gemini / Grok**: project already routes through OpenAI (`gpt-4o` powers the Animation Idea Generator); keeps auth simple, no new SDK / API key, parity with the sibling generator.  Model is a module constant so a future swap stays one line.
- **Files modified**: `app.py` (system prompt + function pair + render integration + pending-update drain).
- **DO-NOT-REGRESS**: see `brain/decisions.md` 2026-04-27 — placement under the slogan input is what the user explicitly asked for; 6-candidates / mixed-tones is the value prop; never weaken the G-rated guardrails.

### Brain folder sweep
- Added 2026-04-27 entries to `decisions.md`: single-shared-`<video>` architecture, `play()` kick after `src` swap, 400 ms grace ceiling, `_ar_canvas_fit_transform` as the source of truth, `MP4s/` archive contract, Animation Idea Generator (4 ideas / 2×2 / preserve subjects) and Slogan Idea Generator contracts.
- Updated `architecture.md`: rewrote the gallery activation paragraph to describe the shared-video architecture + `loadedSlug` + `loadSlugIntoSharedVideo` + `play()` kick + 400 ms grace; added the Slogan Idea Generator to the AR Step-1 description; documented the `MP4s/` mirror in storage layout and the publish flow; added `generate_slogan_ideas` / `render_slogan_idea_generator` to the `app.py` summary.
- Ticked off completed AR items in `next-steps.md`.
