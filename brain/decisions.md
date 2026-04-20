# Decisions

## Active Decisions

### 2026-04-01 — Streamlit as the UI framework
- **Decision**: Use Streamlit for the entire app rather than a separate frontend framework.
- **Reason**: Fastest path to a working internal creative tool. Single Python codebase. Built-in file upload, session state, image display, layout columns.
- **Trade-off**: Single-threaded reruns on every interaction. No real-time updates without polling. UI customization requires CSS injection hacks.

### 2026-04-01 — OpenAI gpt-image-1.5 as the sole image generation model
- **Decision**: All image generation (new, variation, edit, slogan) uses `gpt-image-1.5` through the OpenAI Python SDK.
- **Reason**: Best quality for souvenir postcard artwork at the time. Supports generate, edit, edit-with-mask, and transparent background modes.
- **Note**: No multi-provider image routing exists. Adding a second image provider would require a routing layer.

### 2026-04-01 — Local-only image processing pipeline
- **Decision**: All crop, resize, TIFF export, validation, and compositing happens locally with Pillow. The API is only used for source image generation.
- **Reason**: Guarantees consistent production output regardless of API changes. Keeps final specs locked (1425×1875, 300 DPI, LZW TIFF).

### 2026-04-01 — TIFF with LZW as the production output format
- **Decision**: Final postcard exports are always TIFF with LZW compression, RGB mode, 300 DPI.
- **Reason**: Industry standard for print production. Direct Photoshop compatibility. Lossless compression.

### 2026-04-01 — Separate front and back canvas sizes
- **Decision**: Front artwork is **1410×1875** (4.70×6.25 in, updated Apr 18). Postcard back is 1500×1950 (5.00×6.50 in).
- **Reason**: Back is slightly larger to include the printed border (0.125 in per side). Front was retuned from 1425 → 1410 to match the AR postcard print template exactly.

### 2026-04-01 — Style system with categories, presets, and templates
- **Decision**: Styles are organized into explicit categories with strong per-style rendering instructions, separate from subject prompts and design templates.
- **Reason**: Prevents all postcards from collapsing into the same painterly look. Allows mixing subject and style independently.

### 2026-04-01 — Versioned output folders instead of overwriting
- **Decision**: Each generation creates a new versioned folder (`base`, `base_v2`, `base_v3`, ...). Never overwrite existing runs.
- **Reason**: Preserves every generation for review, comparison, and lineage tracking.

### 2026-04-01 — Metadata JSON per generation
- **Decision**: Every generation saves a JSON file with the full prompt, style, template, crop settings, paths, and base-image lineage.
- **Reason**: Enables history browsing, variation/edit lineage, and future session recovery.

### 2026-04-08 — Layered image generation (subject + background)
- **Decision**: Support separate subject and background layer generation from a single postcard concept prompt, with local compositing.
- **Reason**: Enables independent animation of subject and background for AR video workflow. Gives more control over compositing.
- **Trade-off**: Two API calls per generation instead of one. Requires carefully matched prompts via shared scene blueprint.

### 2026-04-08 — Three separate output roots for layered images
- **Decision**: Layered mode exports to `SUBJECT IMAGES/`, `BACKGROUND IMAGES/`, `FINAL CONCEPT IMAGES/` instead of `outputs/`.
- **Reason**: Clean separation for the video pipeline to pick subject/background sources independently.

### 2026-04-08 — Chroma-key approach for AR video
- **Decision**: Use solid chroma-key sides (Green/Blue/Red/Purple) on the video stage reference for MyWebAR-style keying.
- **Reason**: Simple, reliable keying. Compatible with FFmpeg colorkey filter and web-based AR tools.

### 2026-04-08 — Multi-provider video generation (OpenAI Sora + Google Veo)
- **Decision**: Support both OpenAI Sora (sora-2, sora-2-pro) and Google Veo (veo-3, veo-3.1) for video generation.
- **Reason**: Different strengths per provider. Sora supports remix/edit. Veo supports higher resolutions and extensions.
- **Trade-off**: Two different SDK integrations, two different polling patterns, two different retry strategies.

### 2026-04-08 — Master-then-split approach for layered video
- **Decision**: Generate one synchronized master animation, then split into subject/background/final layers locally using frame-by-frame difference mapping.
- **Reason**: Avoids timing mismatches between independently generated subject and background animations. One API call instead of two.
- **Trade-off**: Splitting quality depends on difference map thresholds and tracking mask accuracy.

### 2026-04-08 — AR-safe framing as a prompt constraint (not post-processing)
- **Decision**: AR-safe framing (postcard stays locked on screen) is enforced via detailed prompt instructions, not via post-processing stabilization.
- **Reason**: Simpler implementation. Works across all video providers. Post-processing stabilization would require motion tracking.
- **Trade-off**: Model compliance varies. Some generations may still drift slightly.

### 2026-04-08 — Local faster-whisper fallback for Director Prompt Builder
- **Decision**: When cloud transcription (OpenAI/Gemini) fails due to quota or connection issues, fall back to local `faster-whisper` with the `base` model.
- **Reason**: Ensures the Director Prompt Builder always works, even offline or under quota limits.
- **Trade-off**: First run downloads the model. Quality is lower than cloud transcription.

### 2026-04-08 — Postcard back layout fully local (no API)
- **Decision**: The postcard back renderer uses only Pillow drawing. No OpenAI calls.
- **Reason**: Layout is deterministic and must match exact print specs. API generation would introduce variability.

### 2026-04-08 — QR badge via PSD template recoloring
- **Decision**: QR badge uses a PSD template (`scan_watch_template.psd`) that is recolored locally per artwork palette.
- **Reason**: Consistent badge design. Template-based approach ensures the `SCAN & WATCH` text and layout stay locked.

### 2026-04-08 — Slogan graphics generated via OpenAI, placed locally
- **Decision**: Slogan artwork is generated as a transparent PNG via OpenAI, then transformed and composited locally.
- **Reason**: AI-generated slogans have better typography variety than pure Pillow text rendering. Local placement gives precise control.

### 2026-04-11 — Nano Banana kept as visible but disabled option
- **Decision**: Nano Banana appears in the video model list but is not wired to any provider.
- **Reason**: Placeholder for future Google image-generation model support. Keeps the UI ready.

### 2026-04-13 — 8th Wall OSS (self-hosted) as the AR runtime
- **Decision**: Use the open-source `@8thwall/xrextras` + `@8thwall/engine-binary` (MIT-licensed, vendored via `node_modules/`) for image-target AR, loaded via CDN in our own HTML templates.
- **Reason**: No ongoing AR platform fees. Keeps every experience self-hosted on Cloudflare Pages so the postcard catalogue keeps working indefinitely, even if 8th Wall changes its hosted product.
- **Trade-off**: We own the runtime surface, so any breakage in CDN URLs or engine-binary is on us. Mitigation plan: mirror vendor files (option A) and switch to MindAR (option B) if a critical incident hits.

### 2026-04-13 — Single-project gallery (one QR for the entire catalogue)
- **Decision**: All postcards publish as entries in a single Cloudflare Pages project at `AR OUTPUTS/vizualizer-ar/`, served from one stable URL (`vizualizer-ar.pages.dev` or `AR_PUBLIC_DOMAIN`).
- **Reason**: Customers scan one QR code once; any postcard we ever print can be added to the catalogue later without needing a new QR. Simplifies print layouts and reduces QR variance.
- **Trade-off**: The gallery grows unbounded; future cleanup / versioning will need a purge strategy.

### 2026-04-13 — Drop layered subject/background image + video generation
- **Decision**: Remove the "separate subject and background" toggle, the master-then-split video flow, and the dedicated `SUBJECT IMAGES/`, `BACKGROUND IMAGES/`, `FINAL CONCEPT IMAGES/`, `SUBJECT VIDEOS/`, `BACKGROUND VIDEOS/`, `FINAL CONCEPT VIDEOS/` output roots.
- **Reason**: Two API calls per generation + frame-level difference mapping introduced too much failure surface and edge-case UI; quality was worse than a single composited generation with local finalization.
- **Trade-off**: No per-layer animation isolation. Acceptable because the AR overlay is a single MP4 over a printed marker; the chroma shader handles transparency at playback.

### 2026-04-14 — Client-side WebGL chromakey (drop server-side alpha WebM)
- **Decision**: Ship raw H.264 MP4s as overlays; do chromakey at playback with a `chromakey-video` fragment shader (BT.709 distance + smoothstep + spill).
- **Reason**: MP4 plays on every mobile browser with audio and without the VP9 yuva420p alpha-encode pitfalls. Shader parameters (`similarity`, `smoothness`, `spill`) are tweakable per experience.
- **Trade-off**: Requires WebGL; but the 8th Wall runtime already needs WebGL, so this is free. FFmpeg alpha export remains available (`export_transparent_webm*`) for non-AR use cases.

### 2026-04-14 — Legacy gallery rekey tool
- **Decision**: Add `tools/ar/rekey_gallery_overlays.py` to migrate existing `overlay.webm` gallery entries to keyed `overlay.mp4` non-destructively (with `.bak` backups, `--dry-run`, `--only <slug>`).
- **Reason**: Rolling out the shader keyer without republishing every postcard manually — the tool resolves source MP4s from past video runs and updates the manifest + redeploys.

### 2026-04-15 — AI slogan generation re-baseline
- **Decision**: Regenerate slogan graphics via `gpt-image-1.5` with a dedicated `build_slogan_graphic_prompt` in `slogan_art.py` (transparent PNG), plus an in-paint variant (`plan_front_slogan_edit` → `create_front_slogan_edit_mask`) for placing text inside existing artwork.
- **Reason**: Earlier direct procedural rendering produced weak typography; the AI graphic is higher-quality but benefits from mask-based in-painting to stay inside the design's palette and composition.
- **Trade-off**: AI calls cost more; we cache recent slogans in `AR_SLOGAN_CACHE_DIR` keyed by prompt so control sliders don't re-call the API.

### 2026-04-16 — Add Kling 2.6 Pro + Seedance 2.0 video providers
- **Decision**: Ship five video providers total: Sora 2, Veo 3.1, Kling 2.6 Pro (HS256 JWT via PyJWT), Grok Video (REST), Seedance 2.0 (ByteDance via `fal-client`).
- **Reason**: Different providers are stronger at different motion styles (Kling for realistic subject locomotion, Seedance for stylised, Veo for higher resolution, Sora for composition) and having five gives us graceful fallback when any one hits capacity.
- **Trade-off**: Five auth schemes and polling shapes to maintain. Mitigated by `background_tasks.start_video_generation` unifying the thread + progress contract.

### 2026-04-17 — Sticker + Screen print product surfaces
- **Decision**: Promote Sticker and Screen print from ad-hoc modes to first-class product types alongside Postcard, with canonical dimensions in `product_specs.py` and a top-bar product switch that routes outputs to `Designs/<Product>` + `Animations/<Product>`.
- **Reason**: Product lines share the same creative pipeline but need different final specs (sticker die-cut min/max, screen print 14×15"); centralizing in `product_specs` avoids sprinkling magic numbers.
- **Trade-off**: Some UI pieces (e.g. slogan / QR / postcard back) are still postcard-only and must be guarded by `is_sticker_product`/`is_screen_print_product`.

### 2026-04-18 — Folder reorganization (Designs/, Animations/, Live Products/, AR OUTPUTS/)
- **Decision**: Replace the scattered `outputs/`, `outputs2/`, `PNG OUTPUTS/`, `SUBJECT *`, `BACKGROUND *`, `FINAL CONCEPT *`, `PRODUCT OUTPUTS/`, `REELS OUTPUTS/`, etc. with four clean roots:
  - `Designs/{Postcards,Stickers,Screen Prints,_user_uploads}` — all source artwork.
  - `Animations/{Postcards,Stickers,Screen Prints,_transparent_cache}` — all animations.
  - `Live Products/<product line>/<slug>/` — finalized print-ready bundles.
  - `AR OUTPUTS/vizualizer-ar/` — hosted AR gallery.
- **Reason**: The new layout matches how creative output is categorised mentally (source ↔ animation ↔ finalized ↔ live). Keeps legacy `outputs/` and `outputs_video/` present but read-only for historical runs.
- **Trade-off**: History loaders have to scan both legacy and new roots (`LEGACY_OUTPUTS_DIR`, `LEGACY_OUTPUTS_VIDEO_DIR` re-exported from `utils.py`).

### 2026-04-18 — Remove "edit animation" + "separate subject/background" + Reels
- **Decision**: Drop three features: the video edit-animation action (APIs don't support arbitrary MP4 editing), the subject/background separation toggle on the image side, and the standalone Reels workspace.
- **Reason**: Edit-animation misled users (only Sora `input_video` works and only via our Remix/Extend panel); subject/background was deprecated by the AR pipeline; Reels duplicated the video workspace.

### 2026-04-18 — UI chrome: AR always-on, Brand + Calm in footer, single-column AR
- **Decision**: Move Brand and Calm-mode pills to a new footer; promote "AR setup" to always-visible in the header; render AR setup full-width (no side panels) with a single render function.
- **Reason**: AR is the most important finalization step; it should always be reachable. The 3-column layout makes the 3D editor too cramped.

### 2026-04-18 — Audio workspace (ElevenLabs + GPT-4o "audio director")
- **Decision**: Ship a third media mode (Audio) that analyzes an animation via GPT-4o and generates SFX, voice, and music via ElevenLabs, with per-layer mixing and optional lipsync.
- **Reason**: Postcard animations are silent by default; customers asked for ambient audio + light narration without hand-editing in a DAW.
- **Trade-off**: Lipsync quality depends on mouth-timing detection; falls back to motion-diff heuristics when no face is found.

### 2026-04-19 — Three.js AR plane editor (custom component)
- **Decision**: Build a Streamlit custom component (`viz_ar_plane_editor` at `assets/ar_plane_editor/index.html`) with Three.js 0.160 + OrbitControls + TransformControls; colored gizmo handles for scale/offset/rotation; Auto-fit / Reset / Preview buttons; no external 3D editor.
- **Reason**: Lets the user align the AR overlay against the marker with full 360° orbit, matches the MyWebAR UX, and produces the same transform shape (`scale_x/y`, `offset_x/y/z`, `rotation_z`) stored in the gallery manifest.

### 2026-04-19 — Preview mode renders phone + procedural room, on-demand only
- **Decision**: The phone chassis is hidden unless the user taps "Preview". Preview swaps the scene background to a procedural wood-floor room, moves the camera to a zoomed-out vantage `(0, 3.2, 3.8)`, and shows a "Start AR" landing screen; audio stays muted until the user taps Start AR (browser autoplay rules).
- **Reason**: Mirrors the real customer experience (landing → permission grant → animation starts) and keeps the editor canvas uncluttered while aligning the overlay.

### 2026-04-19 — Instant gizmo updates (one rerun per component event)
- **Decision**: Remove redundant `st.rerun()` calls after `ar_plane_editor` returns a `_action="transform"` payload. Rely on Streamlit's built-in rerun when `setComponentValue` fires.
- **Reason**: The double rerun caused a full-iframe reload and visible lag ("loading screen") on every gizmo drag.

### 2026-04-19 — Two-step AR setup + Library modal (footer pill)
- **Decision**: Collapse AR setup into two steps:
  1. **Finalize design** — slogan + QR + back previews, all placement sliders.
  2. **AR setup** — 3D plane editor, chroma controls, publish button.
  Move the gallery list and finalized-pair previews into a `st.dialog` accessed via a "Library" pill in the footer (`?library=1`).
- **Reason**: The original four-section AR page was cluttered; the gallery display belongs outside the primary workflow; this shape matches how customers think about "finalize → publish".

## Current Gaps

- **No multi-provider image routing** — All image generation is OpenAI `gpt-image-1.5`. No fallback or A/B testing on the image side.
- **No automated tests** — No unit tests, integration tests, or CI pipeline.
- **No authentication** — The app runs fully open on localhost. No user auth, no access control.
- **No database** — All state is file-based (JSON metadata, file system directories). No full-text search or indexing.
- **Single-threaded UI with partial background threads** — `background_tasks.start_video_generation` now runs generations off-thread, but most UI work still reruns the whole app on every interaction.
- **Huge `app.py`** — 17,400 lines in one file. Should be split into route/feature modules (header, image workspaces, video workspace, audio workspace, AR setup, providers, gallery).
- **No error recovery for partial generation** — If a batch generation fails mid-run, partial results are saved but the UI doesn't offer a clean resume.
- **PNG converter lacks progress feedback** — Bulk conversion runs synchronously with no per-file progress.
- **No versioning for custom templates** — Template edits overwrite in place with no undo.
- **Dead/unused render functions** — `render_video_workspace_coming_soon`, `render_bookmarked_designs`, `render_ar_workspace_controls`, `render_ar_workspace_center_preview` have no callers but still live in `app.py`.
- **`WORKSPACE_OPTIONS` constant is out-of-sync** — Lists only three workspaces; five actually exist (FRONT, POSTCARD_BACK, QR, PNG, AR).
- **Gallery growth unbounded** — `vizualizer-ar` manifest has no expiry / archive strategy; old experiences will clutter the gallery long-term.
- **AR setup relies on Wrangler being installed** — No in-app fallback if `wrangler whoami` fails; publish button is hidden but the UX could guide setup better.
- **AR runtime is CDN-dependent** — 8th Wall `engine-binary` + A-Frame are loaded from CDN; outage would break live scans. Mitigation: vendor the files (Option A) — not yet implemented.
- **Legacy `outputs/`, `outputs_video/` still scanned** — History loaders walk both legacy + new roots; a migration pass would simplify.
