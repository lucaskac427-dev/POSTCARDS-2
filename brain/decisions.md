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

### 2026-04-20 — Two-stage chroma (pre-publish despill + playback shader)
- **Decision**: Ship chroma transparency through two complementary stages — (1) `chroma_pipeline.export_despilled_mp4()` runs a morphological despill + edge cleanup on the MP4 *before* publish (written to `_DESPILL_CACHE_DIR`), then (2) the gallery page applies the existing BT.709 shader at playback. Both stages read the same `{chroma_hex, similarity, smoothness, spill}` parameters from the manifest.
- **Reason**: The playback-only shader left visible purple/green edges on splash/particle effects. Doing a pre-pass server-side gives clean mattes while keeping live audio and small file sizes (raw H.264 MP4 + shader, no VP9 alpha). Combined they match MyWebAR quality without either compromise.

### 2026-04-20 — MyWebAR-style tunable chroma in the editor
- **Decision**: Expose `chroma_hex`, `similarity`, `smoothness`, `spill` as live controls (color picker + 3 sliders + reset) in a floating `#chromaPanel` inside `ar_plane_editor`. Values persist to session state via a new `_action="chroma"` payload and land in the manifest at publish time.
- **Reason**: A single global despill can't handle every clip; per-experience tuning matches the workflow the user already knew from MyWebAR and gives frame-accurate control without a rebuild round-trip.

### 2026-04-20 — Pause the video in edit mode; decouple slider `input` from Streamlit
- **Decision**: In `ar_plane_editor`, the overlay `<video>` is **paused** in edit mode (`primeFirstFrame()` pushes one frame into the `VideoTexture` then pauses). A Play/Stop button in `#chromaPanel` lets the user toggle playback while tuning. Chroma sliders update shader uniforms on `input` (local only) and commit to Streamlit on `change` (mouseup). The render-handler skips `applyOverlayTransform()` while `state.userDragging` is true or the delta is near-zero.
- **Reason**: Auto-playing the video in edit mode spent GPU budget decoding 30 fps of video, and every `input` tick fired a full Streamlit rerun — together causing the "very glitchy" gizmo + slider behaviour. Pausing kills the decode cost; `change`-based commits kill the rerun storm; the drag guard kills "snap back" flicker.

### 2026-04-20 — Content-addressed uploads in `_ar_upload_to_disk`
- **Decision**: `_ar_upload_to_disk(upload, destination)` now derives a stable filename from `hashlib.sha1(data).hexdigest()[:12]`, writes once with an atomic `.part → replace()`, and returns the same path on subsequent reruns if content is unchanged. Previously it blindly overwrote `destination` on every rerun.
- **Reason**: Streamlit re-hands the same `UploadedFile` object on every rerun. A slider move → rerun → file rewrite → fresh `st_mtime_ns` → `_ar_setup_heavy_cache` + `_ar_slogan_signature` cache bust → unwanted `_ar_generate_ai_slogan()` call → new OpenAI wordmark on every slider tick. Content-addressed paths keep mtime stable, which keeps the caches warm and the slogan artwork consistent during placement.

### 2026-04-20 — Full-width AR plane editor in Step 2
- **Decision**: Replace the `[1, 2, 1]` three-column Step 2 layout with a top strip `[2, 1]` (settings + chroma override), a container-width `ar_plane_editor` (`height=760`), and a bottom strip `[2, 1]` (what-ships + Publish). The editor is no longer wrapped in a column.
- **Reason**: The 3D editor is the focus of Step 2; the previous layout gave it ~50% of horizontal space. Full-bleed lets the user actually orbit and place the overlay without fighting the viewport. Sibling controls are visually lighter and placed where they don't compete for vertical space.

### 2026-04-18 — Chroma key: simple binary discard + retuned defaults (supersedes speckle-protection / neighbour-voting)
- **Decision**: The `chromakey-video` fragment shader is locked to the professional-tool form — a single binary `discard` inside the key ball plus a narrow spill-suppression fade just outside it, with **no neighbourhood sampling at all**.  Per-experience tuning is delivered by the existing `chromaHex / similarity / smoothness / spill` uniforms; default values ship as **0.28 / 0.14 / 0.80** across every call site (editor sliders, `AR_CHROMA_DEFAULTS`, `build_ar_page`, `add_experience_to_gallery`, gallery template fallbacks, single-experience template fallbacks).
- **Reason**: Three iterations of "smart" logic (speckle-protection 4-neighbour vote, 3-of-4 majority vote, edge colour-bleed from least-keyed neighbour) each introduced new failure modes when the subject's chroma sat near the key — specifically purple-keyed underwater scenes where the ocean's blue is ~0.36 from purple in (Cb, Cr) space.  H.264 4:2:0 codec noise wobbles individual subject pixels across the boundary every frame; any scheme that looks at neighbours either punches speckle holes, smears purple into the subject, or wipes out whole subject patches.  A pure binary discard is predictable, fast, mobile-Safari-safe, and matches how Nuke / Keylight / DaVinci / OBS handle chroma keys.  The new defaults (tighter `similarity`, wider `smoothness`, strong `spill`) specifically target AI-generated videos with saturated purple backdrops + chromatically-adjacent subjects, which is the actual production use case.
- **Supersedes**: the "Two-stage chroma (pre-publish despill + playback shader)" decision above — `chroma_pipeline.export_despilled_mp4` still exists but `_ar_prepare_despilled_overlay()` is an explicit no-op (see the function docstring); the shader is the single source of truth for edge cleanup now.  `chroma_pipeline.py` is retained for stage-reference canvas prep and the Grok / OpenAI prompt builders it also houses; only the despill path is dormant.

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

### 2026-04-21 — Start-AR overlay has a redundant-dismissal contract (DO NOT SIMPLIFY)
- **Decision**: `window.vizDismissStart` is defined in a small standalone `<script>` block *before* the main IIFE in `templates/ar/gallery_page.html`, and is wired up via FOUR parallel paths (inline `onclick`, inline `ontouchend`, document-level capture listeners, 600 ms safety setTimeout).
- **Reason**: three separate iOS Safari failure modes (300 ms tap delay without `touch-action: manipulation`, animating-`transform` hit-test flake, stacking-context misresolution) plus one generic JS failure mode (late listener attachment failing silently if anything earlier in the IIFE throws) all collapsed single-path dismissal into "tap does nothing".  The overlay blocking the camera feed is a P0 bug that the user has explicitly called out as "never allow this to happen again".
- **Consequence**: any future refactor must preserve ALL FOUR paths and keep the function defined synchronously in markup order.  See session-log 2026-04-21 for the full regression list.

### 2026-04-21 — Chroma-key shader has a `ready` uniform gating every fragment (DO NOT REMOVE)
- **Decision**: The `chromakey-video` shader schema carries a `ready` float uniform (default 0), and the fragment shader's first line is `if (ready < 0.5) discard;`.  JS flips it to 1 only when the paired `<video>` has decoded its first frame, at the same synchronous moment it starts video + audio.
- **Reason**: `preload: none` + MP4 demux/decode time means there is a 100–600 ms window where the GPU texture bound to the `<video>` element is a black buffer.  Without the gate, the shader renders a giant black quad (plane scale ≈ 3.5× marker width) that fills the viewport ("black box takes over the entire screen") — the exact symptom users reported.
- **Alternative considered + rejected**: `object3D.visible = false` until loadeddata.  xrextras re-asserts `visible = true` on every detection tick, so we'd need a RAF loop to fight it (already in use for grace-window pose pinning, but layering another concern on it makes the lifecycle harder to reason about).  A GPU-side discard is cheaper, atomic, and cannot be overridden by A-Frame / xrextras.

### 2026-04-21 — `playAudioFor` must only reset `currentTime` when src changes (DO NOT REGRESS)
- **Decision**: The reset `globalAudio.currentTime = 0` inside `playAudioFor` is gated on `srcChanged`.  Unconditional reset was a latent bug masked for weeks.
- **Reason**: `xrimageupdated` fires ~60 Hz while a postcard is in frame.  Unconditional reset turned continuous playback into a 16 ms loop of the song's first instant — the user would hear the song "trying to start" instead of playing.  The single authoritative restart-from-zero path is now `atomicStart` via the src-change branch.

### 2026-04-21 / REVERSED 2026-04-23 — Video-generation duration default is MAX, not fast-iteration
- **Decision (current)**: The default `video_duration_seconds` on model change is `max(duration_options)` (15 s for Grok).  DO NOT re-introduce a `_FAST_ITER_DURATION_BY_PROVIDER` table that snaps to the minimum — the user explicitly rejected that UX: their normal workflow is direct 15 s generation, and the short-default forced them to change the dropdown on every run.
- **Reason the fast-iteration default was undone**: User feedback (2026-04-23) — "undo the 4 second thing. i only generate 15 second animations so dont do what you did. i was doing 15 second animations and id have a result within 45-90 seconds." The slowdown the user was feeling was a **real xAI backend regression**, not a duration issue; the fast-default was papering over it.  See the "Grok submission payload" decision below for the genuine fix.

### 2026-04-23 — Grok submission payload must be resized + JPEG-encoded (DO NOT REGRESS)
- **Decision**: Before POSTing to `https://api.x.ai/v1/videos/generations`, the stage reference image is resized to Grok's native 1280×720 output size and encoded as JPEG q=92 before base64-ing into the `image.url` data URI.  The archival PNG is still saved to disk at full 1792×1024 for design review; only the upload payload is shrunk.
- **Reason**: The full 1792×1024 PNG was 2-5 MB → 3-7 MB base64 → 4-8 s upload on typical residential uplink.  That upload time was the largest avoidable contributor to the "Grok took 5 minutes for 15 s" regression the user reported.  JPEG q=92 at 1280×720 lands at 150-400 KB (~200-550 KB base64) — 15-25× smaller — and is visually indistinguishable from the PNG for a flat-chroma stage reference.  Grok renders at 1280×720 regardless of the source image size, so anything larger is wasted bytes the backend throws away.
- **Why not JPEG the PNG on disk too**: the on-disk PNG is what designers review + what the Extend tab re-uses.  Lossless is the right choice for that archive.  Only the network payload is lossy.
- **Consequence**: any new xAI submission (e.g., image-to-image extension calls) that passes a stage reference MUST resize + JPEG-encode the payload by the same 1280×720 / q=92 contract.  If xAI later exposes native 4K output, bump the payload target to match — not above.

### 2026-04-23 — AR audio comes from the `<video>` element's own audio track — NO separate `<audio>` element (DO NOT REGRESS)
- **Decision (current, authoritative)**: The overlay `<video>` element IS the audio source.  Each postcard has one `<video id="viz-overlay-...">` per experience, created `muted=true` at page load **as a JS property only** — NOT via `defaultMuted=true` and NOT via the HTML `muted=""` attribute.  Under the Start-AR user gesture, we iterate every video and call `v.muted = false; v.play()` synchronously, then `.pause()` in the `.then()` so only the active card is audible.  iOS Safari grants per-element unmuted-autoplay privilege on successful gesture-bound play, which persists for the element's lifetime — subsequent `.play()` calls from `atomicStart(slug)` / `onImageUpdated` produce audio without another user tap.  On activation (`atomicStart`) we set `v.muted = userMutePref; v.play()`; on deactivation (`silence`) we `v.pause()` which stops both video and audio in one op.
- **Reason**: This is the baseline pattern the gallery shipped with and it worked.  Two subsequent "improvements" broke it:
  1. **Separate `<audio>` element + global swap-src approach (2026-04-21)**.  Introduced to solve the "two audio tracks briefly overlap" race, but created a new class of failures: `<audio>` is subject to the iOS silent-mode hardware switch in ways `<video playsinline>` isn't, media-element autoplay contracts are granted per-element so a prime unlock on the shared `<audio>` element didn't transfer reliably, and sync between the video texture and the separate audio element was never perfectly atomic.  Users reported "total silence" with ringer on, on devices where `<video>` audio worked fine in other sites.
  2. **Web Audio API bypass wrapping that `<audio>` element (2026-04-23 first attempt)**.  `createMediaElementSource(globalAudio)` re-routes the element's output through Web Audio — but if the `AudioContext` is suspended, tainted (CORS), or any step fails, the element becomes silent EVERYWHERE, including through its default route.  Net effect: compounded the original problem instead of fixing it.
  The video-element path sidesteps all three bugs: `<video playsinline>` with an audio track plays audio via iOS's "video playback" category which is not affected by the silent switch the same way `<audio>` is, it's one element per card so sync is trivial, and the gesture-bound unmute unlock is granted directly to the element that will produce the audio.
- **The Start-AR unlock contract** (DO NOT change): a synchronous forEach loop under the Start-AR tap that does `v.muted=false; v.play().then(() => v.pause())` for every video element.  All `.play()` calls in this loop count as gesture-bound because they execute in the same task as the tap handler; iOS grants unmuted-autoplay to each.  `.pause()` in `.then()` stops playback but does NOT revoke the privilege.
- **The audio watchdog contract** (DO NOT re-introduce force-muting all videos): the RAF loop keeps EVERY NON-ACTIVE video muted, and sets the ACTIVE video's muted flag to match `userMutePref`.  Previous bugs unconditionally re-muted every video 60×/sec, which re-muted the active card between `atomicStart`'s unmute and the next playback tick, producing silent audio even when everything else was correct.
- **Mute button contract**: toggles `userMutePref`.  On change, applies `v.muted = userMutePref` to the ACTIVE card's video only; the watchdog picks up the change on the next RAF tick.  Do NOT pause on mute — keeping the video playing maintains texture refresh + tracking smoothness; only the audio track is affected.
- **Build tag**: `20260423-preserve-ios-audio-grant`.  Console log for a healthy unlock: `[viz] unmuted-autoplay UNLOCKED for <slug> muted=false` (× N experiences), then `[viz] atomicStart <slug> readyState=... muted=false` when a card activates, then `[viz] audio+video playing: <slug> muted=false readyState=4`.
- **What NOT to do**: (a) reintroduce a separate `<audio>` element; (b) re-add `createMediaElementSource` / any Web Audio routing; (c) set `v.muted = true` anywhere other than init / fallback-on-rejection / watchdog-for-inactive-cards; (d) force-mute every video in the watchdog regardless of active state; (e) set `defaultMuted = true` or the HTML `muted=""` attribute on the overlay video element — both cause `.load()` / media-element-reset to re-mute the element which also revokes iOS's unmuted-autoplay privilege.

### 2026-04-23 — NEVER seek currentTime after the Start-AR unlock (DO NOT REGRESS)
- **Decision (authoritative)**: No code path — not `silence()`, not `atomicStart()`, not the preload pass, not the unlock pass `.then()` — may call `v.currentTime = N` on an overlay video after the Start-AR gesture has fired.
- **Reason**: On iOS Safari, seeking a `<video>` element to any position causes the browser to verify that the seek target is in the memory buffer.  If the target position was evicted (common for 15 s / 20 MB videos after the user has watched 5+ seconds), the browser drops `readyState` from ≥ 2 → 1 (HAVE_METADATA) and starts a fresh network fetch to re-buffer the seek point.  This re-fetch takes 3-6 seconds on typical mobile connections.  The visible symptom is the user putting the camera on a postcard and seeing nothing for 6 seconds.
- **How this was the hidden bug**: `silence(slug)` called `v.currentTime = 0` every time a card was switched away from.  This unconditional seek, on re-scans after any significant playback, caused `makeActive()` to always take the slow "wait for `loadeddata`" branch instead of the instant `atomicStart()` path.  The problem only manifested on the SECOND (or later) scan, which is why it survived previous testing.
- **What we do instead**: `silence()` only calls `v.pause()`.  `atomicStart()` calls `v.play()` from wherever the video is.  For a looping 15 s animation, resuming from the paused position is indistinguishable from restarting: the loop brings it back to the opening shot within seconds.  Audio also resumes from the same position — fine for ambient/nature tracks.
- **Symptom if this regresses**: re-scanning any card takes 3-6 seconds (the 2.5 s makeActive safety net fires, then another few seconds of network re-buffer).  First scans are fast; subsequent scans are slow.  Check `grep -n 'currentTime' gallery_page.html` — any assignment (not a read) in the post-unlock code path is a regression.

### 2026-04-23 — Preload pass: muted play→pause ONLY, never .load() (DO NOT REGRESS)
- **Decision (authoritative)**: The Start-AR preload for snappy switching uses a two-phase approach that runs AFTER the unmute-unlock pass in `runStartSideEffects`:
  1. **Phase 1 (0–280 ms staggered)**: flip each video's `preload` attribute to `'auto'` so the browser proactively fetches — no `.play()`, no `.load()`.
  2. **Phase 2 (500–1400 ms staggered)**: for any card still at `readyState < 2`, call `v.muted = true; v.play().then(() => { v.pause(); v.muted = prevMuted })`.  This forces first-frame decode without calling `.load()`, and restores `muted = false` (the unlock state) in `.then()` so `atomicStart()` has audio.
- **Key rule**: the preload pass NEVER calls `.load()`.  Setting `muted = true` temporarily is safe — it does not revoke iOS unmuted-autoplay privilege.  Only `.load()` revokes it.
- **makeActive wait branch**: when a card's `readyState < 2` at scan time, after wiring `loadeddata`/`canplay`/`playing` listeners, call `v.play().catch()` to restart stalled decode.  The `playing` event → `onReady()` → `atomicStart()`.  Again, NEVER call `.load()` here.
- **Reason late-list cards (Bigfoot, dolphin pod) were slow**: the 6-connection-per-origin cap means cards 5–7 get fewer network bytes during the unlock pass than cards 1–3.  Without a Phase 2 play→pause to force their decode, `makeActive` would hit the wait-for-ready branch with a paused video that had no active play() kicking a fetch — `loadeddata` never fired, 2.5 s safety net was the only recovery.

### 2026-04-23 — NEVER call `HTMLMediaElement.load()` on an overlay `<video>` after Start-AR unlock (DO NOT REGRESS)
- **Decision (authoritative)**: After the Start-AR gesture has unlocked unmuted-autoplay on an overlay `<video>`, no code path — not `makeActive`, not the preload pass, not any error recovery — may call `v.load()` on that element.  `HTMLMediaElement.load()` resets the element's internal resource selection algorithm, which on iOS Safari **revokes the gesture-granted unmuted-autoplay privilege**.  The video continues to play visually via its GL texture, but every subsequent `.play()` call is silent forever (or until another gesture).
- **What this means in practice**:
  - The overlay video construction does NOT set `defaultMuted=true` or `setAttribute('muted','')` (both cause `.load()` to re-mute AND are typically paired with a `.load()` somewhere downstream).  Only `v.muted = true` as a JS property.
  - `makeActive(slug)` uses `v.preload = 'auto'` + attached `loadeddata`/`canplay`/`playing` listeners to wait for readiness.  It does NOT call `v.load()`.  The unlock pass in `runStartSideEffects` already kicked a fetch via `v.play()`, so the loading is in flight by the time any card is scanned.
  - The Start-AR preload loop only flips `preload='none' → 'auto'` (staggered 40 ms).  It does NOT call `v.load()` or fire a muted `.play()` / `.pause()` pattern; the unlock pass already decoded first frames via its unmuted `.play()`.
- **Reason this was silently broken for a full day of debugging**: the old code called `v.load()` twice — once in the preload Phase 1 (for every video, 60 ms staggered, right after unlock), and again inside `makeActive` whenever a card wasn't ready at scan time.  Both sites fired BEFORE the user had any chance to hear audio, so the privilege was always revoked before the first `atomicStart`.  Audio "worked in the baseline" because the baseline never called `.load()` after unlock.  Adding `.load()` was an invisible regression that no previous fix touched.
- **Symptom if this regresses**: camera + video play fine, the Start-AR unlock log prints for every card with `muted=false`, `atomicStart` prints `muted=false`, but no audio ever plays out of the device speakers.  User reports "audio still doesn't work at all".
- **Guard**: the lint/grep contract is `rg 'v\.load\(\)' templates/ar/gallery_page.html` — any match inside the Start-AR code path (post-unlock) is a regression.

### 2026-04-23 (OBSOLETE — see revert above) — Audio prime MUST use the real overlay MP4 at near-zero volume
- **Decision**: The single global `<audio>` element is primed inside `runStartSideEffects` by pointing its `src` at `experiences[0]._audio_src` (the first postcard's real overlay.mp4), setting `muted=false`, `volume=0.0001`, then calling `.play()` under the user's Start-AR tap.  When the play promise resolves we `pause()`, reset `currentTime=0`, set `loop=true`, and restore `volume=1.0`.  A previous `muted=true` trick and a subsequent silent-WAV data URL approach BOTH failed and must not be re-introduced.
- **Reason**: iOS Safari grants media-element autoplay privilege in two distinct buckets — "muted-allowed" and "unmuted-allowed" — decided at the exact moment `.play()` first resolves under a user gesture.  The two failure modes we hit:
  1. `muted=true` unlocks ONLY muted playback; every subsequent unmuted `play()` from `xrimagefound` (no gesture) is rejected with `NotAllowedError` and swallowed by `.catch(()=>{})`.  Symptom: "postcards scan, visuals animate, zero audio plays ever".
  2. A 0-sample silent-WAV data URL was rejected by iOS as a zero-length media file: `.play()` never counted as a successful playback, so no autoplay privilege was granted at all.  Same silent-audio symptom.
- **Why the current pattern works**: iOS registers a real audio playback of a real MP4 audio track (44.1 kHz AAC), grants unmuted-autoplay privilege, and the ~0.01 s of audio that leaks out at volume 0.0001 is physically inaudible (–80 dB below a whisper).  After priming we null `globalAudioSrc` so the first real `playAudioFor()` call still hits the `srcChanged` branch and seeks to 0 before playing, guaranteeing a clean first-card start regardless of which card the user scans first.
- **Build tag**: `20260423-audio-unlock-2-snappy-switch`.  Any future refactor MUST keep the build tag bumped + a console log `[viz] audio UNLOCKED via overlay prime (real-media pattern)` for live-diagnosis.

### 2026-04-23 — Every overlay video must be primed to readyState ≥ 2 at Start-AR (DO NOT REGRESS)
- **Decision**: Inside `runStartSideEffects`, 300 ms after Start-AR we iterate `experiences` and, staggered by 80 ms each, call `.play()` then `.pause()` on every `<video id="viz-overlay-...">` element.  Each video is switched to `preload='auto'` and stays `muted=true` (already the default).  This forces iOS / Chrome / Safari to allocate a decoder and demux enough bytes to reach `readyState >= 2` (HAVE_CURRENT_DATA), leaving each postcard one atomic `play()` call away from visible motion.
- **Reason**: Without priming, `makeActive(slug)` on a fresh card took the slow branch — wait for `loadeddata` / `canplay` — which adds 300-1500 ms between "user walks up to new postcard" and "animation pops out".  User reported this as "switch from one postcard to another is pretty laggy, should feel instantaneous".  The priming loop eliminates the wait by moving ALL postcards' first-frame decode into the first second after Start-AR, behind a loading spinner the user has already accepted.
- **Why muted .play() instead of just .load()**: `.load()` alone pulls container bytes but does NOT allocate a decoder or produce a decoded first frame.  Muted `.play()` forces both.  On iOS 10+, muted video autoplay is unrestricted — no gesture needed — so this is safe to fire ~300 ms after Start-AR even though the user has technically already released the tap.
- **Why stagger by 80 ms**: mobile Safari caps concurrent per-origin connections at ~6.  Firing all 7 primes in one tick saturated the cap and serialized decoding, making the LAST card ready ~4 s later.  An 80 ms stagger lets each fetch start with enough headroom that the browser actually pipelines them.
- **Consequence**: the per-experience `<video>` preload attribute in the gallery template MUST stay at its default (`preload='none'`) — the priming loop upgrades it to `'auto'` at the right moment.  Setting `preload='auto'` in markup would start all 7 fetches during page-load and compete with 8thWall's `getUserMedia`.  Also, the on-active `preload='auto'` flip inside `makeActive` MUST stay, because it's still the correct behavior if the priming loop ever fails (e.g., decoder budget exhausted).

### 2026-04-27 — Single shared `<video>` element for ALL postcards (DO NOT REGRESS)
- **Decision (authoritative)**: The AR gallery (`templates/ar/gallery_page.html`) creates **exactly one** `<video id="viz-shared-video">` element at page load.  Every plane in the AR scene binds its `chromakey-video` shader to this same element.  Activating a postcard = swap `sharedVideo.src` to that postcard's `overlay.mp4` URL, wait for `canplay`, then call `atomicStart(slug)` which flips that plane's `ready` uniform to 1.0 (every other plane stays at 0.0).  At any moment only ONE plane is rendering even though all N planes technically reference the shared video.  Tracking variable: `loadedSlug` (which slug's URL is currently bound to `sharedVideo.src`).
- **What this REPLACES**: the previous "one `<video id="viz-overlay-${slug}">` per experience" architecture (≤ April 26).  That architecture required iOS Safari to keep N concurrent hardware H.264 decoder slots open — and iOS caps that at ~3-4.  Galleries beyond 3-4 cards exhibited the "first 2-3 work, the rest don't" / "random which postcards play" bug — silently failed decode for the later cards because no decoder slot was available.
- **Why this works**: iOS only ever needs ONE decoder slot — guaranteed available no matter how many postcards exist (7, 48, 200).  The unmuted-autoplay privilege is granted ONCE under the Start-AR gesture and applies to every subsequent `src` swap on the same element.  The audio source is intrinsically singular — it is **impossible** to bleed audio between cards because there is only one audio stream playing at any time.
- **Trade-off**: each card switch incurs a ~150-400 ms first-frame decode delay (network bytes are warmed via the existing `fetch()` warmup before the swap, so only demux + first-frame decode runs on switch).  The plane stays at `ready=0` during this window so the user sees the camera feed only — the postcard pops to life when ready, vs. before when half the cards never popped at all.
- **Build tag**: `20260427-shared-video-v2-playkick`.  The single-video block is documented in-place in `gallery_page.html` (large `╔═══╗`-bordered comment around line 1420) — preserve that comment so the next agent doesn't rip the architecture out thinking it's bloat.
- **DO NOT**:
  1. Re-introduce per-experience `<video id="viz-overlay-${slug}">` elements.  This was the iOS decoder-exhaustion regression.
  2. Re-introduce a per-experience `<audio>` element.  See the 2026-04-23 contract above — the shared `<video>`'s own audio track IS the audio source.  Adding a separate `<audio>` reintroduces the silent-mode / Web-Audio-graph failure modes catalogued there.
  3. Move `loadedSlug` tracking into per-plane state.  It MUST stay a single page-level scalar — that's what guarantees only one slug "owns" the `src` at any moment.
  4. Skip the `src` change when the same slug re-activates with `readyState >= 2`.  That fast-path is the whole point of the architecture; removing it makes a re-scan feel laggy.

### 2026-04-27 — `sharedVideo.play()` MUST be called immediately after every `sharedVideo.src` swap (DO NOT REGRESS)
- **Decision (authoritative)**: Inside `loadSlugIntoSharedVideo(slug, onReady)` in `templates/ar/gallery_page.html`, the order is:
  1. `sharedVideo.pause()` (defensive — abort any in-flight play promise so the next `.play()` is clean).
  2. `loadedSlug = slug; sharedVideo.src = url; sharedVideo.preload = 'auto'`.
  3. `sharedVideo.muted = true` (briefly — see below for why).
  4. Wire one-shot `canplay` / `loadeddata` listeners that fire `onReady(true)`.
  5. **Call `sharedVideo.play()` immediately** — even though we're not "starting playback" yet.  Catch and ignore `AbortError` (the next switch will supersede this load and reject the promise harmlessly).
  6. `atomicStart` later flips `muted = userMutePref` and re-asserts `play()` once the plane is ready.
- **Reason**: On iOS Safari, **changing a `<video>` element's `src` does NOT decode the first frame automatically**.  `readyState` stalls at 1 (`HAVE_METADATA`) and `canplay` never fires until something explicitly tells the browser to start decoding.  The shortest path to "decoder is allocated and a first frame is ready" is `.play()`.  Without this kick, the second / third / fourth postcard a user scans would never decode — the user reported "I'll put a postcard and the animation just won't play" while the visuals on the FIRST card worked fine.
- **Why mute briefly during load**: between the moment `src` changes and `atomicStart` decides whether the user wants audio, we don't want a fragment of the new clip's audio leaking out at full volume.  `muted = true` during load + `muted = userMutePref` at `atomicStart` is the clean-handoff pattern.  This does NOT revoke iOS's unmuted-autoplay grant — only `.load()` does (see the 2026-04-23 contract in this file).
- **Why catch `AbortError`**: rapid postcard switching (user scanning two cards within 400 ms) supersedes the in-flight load.  iOS rejects the abandoned `play()` promise with `AbortError` — that's the EXPECTED outcome and must not surface as an error.  Catch by name and silently return.
- **Build tag**: `20260427-shared-video-v2-playkick`.
- **Symptom if this regresses**: first scanned postcard works, every subsequent scan shows "camera only, no animation".  Console log shows `sharedVideo.readyState=1` permanently and `canplay` never fires.

### 2026-04-27 — Grace-after-image-lost is 400 ms (DO NOT increase, DO NOT remove entirely)
- **Decision (authoritative)**: `GRACE_MS = 400` in `templates/ar/gallery_page.html`.  When `xrimagelost` fires for the active slug, we keep the plane visible + the video playing for exactly 400 ms in case the user is just shifting the camera angle and re-engages the same marker.  At 400 ms the grace timer fires, `sharedVideo.pause()` is called, and the plane's `ready` uniform is flipped to 0.0.  `STALE_ACTIVE_MS = 500` controls when a competing `xrimagefound` for a different slug can promote past a stale active card during the grace window.
- **What this REPLACES**: a 3500 ms "leg room" grace window that was the user's original request, but in practice caused two separate failure modes:
  1. Animations bleeding into the next postcard the user scanned (the grace-pinned old card still owned `activeSlug` for 3.5 s while the new card tried to take over).
  2. With `STALE_ACTIVE_MS` originally set higher than `GRACE_MS`, the stale-active lockout protected the grace-pinned card from being superseded — making the second postcard the user scanned simply not activate at all.
- **User contract (explicit)**: "if I move off of a postcard, that animation basically stops.  Unless I go back to it like super quickly, but not 3.5 seconds."  400 ms IS "super quickly".  The 3.5 s window is permanently retired.
- **DO NOT**:
  1. Raise `GRACE_MS` above 600.  The user explicitly rejected longer grace.
  2. Lower `GRACE_MS` to zero (no grace at all) — small camera shake / passing hand momentarily occluding the marker would otherwise pop the animation off-and-on every frame, looking broken.
  3. Set `STALE_ACTIVE_MS < GRACE_MS`.  Stale promotion must be possible BEFORE the grace timer naturally expires, otherwise grace-locked cards trap activation and "the second postcard doesn't work".  Current ratio (500 / 400) is intentional.

### 2026-04-27 — AR overlay video fills the camera frame at 1280×720 — `_ar_canvas_fit_transform` is the source of truth (DO NOT REGRESS)
- **Decision (authoritative)**: Every gallery experience publishes with an `overlay_transform` whose `scale_x` / `scale_y` is computed by `_ar_canvas_fit_transform()` in `app.py` (around line 12529).  That function returns the transform that makes a 1280×720 (16:9 horizontal) overlay video display at full size *centered on the marker* in the AR camera frame — no zoom, no crop, no "invisible frame cutting off the subjects".  `DEFAULT_OVERLAY_TRANSFORM` in `eightwall_publish.py` carries the same canvas-fit values; both call sites must agree.
- **Manifest hygiene**: `_migrate_legacy_entry()` in `eightwall_publish.py` is run on every `rebuild_gallery_index()` and (a) strips any `uv_crop` field carried over from pre-Apr-25 entries (the legacy crop mechanism that caused subjects to be sliced off mid-frame), and (b) refreshes any stale `overlay_transform` scale values to the current canvas-fit numbers.  The manifest is the single source of truth — any legacy entry gets fixed up automatically the next time the gallery rebuilds.
- **Why 1280×720 specifically**: every video provider we currently use renders at 1280×720 as their native landscape output.  Grok's submission payload is also resized + JPEG-encoded at 1280×720 (see 2026-04-23 contract).  Asking for any other size is a guaranteed mismatch — the canvas would either be cropped (taller plane, video shorter) or letterboxed (wider plane, video narrower).
- **DO NOT**:
  1. Hand-edit `scale_x` / `scale_y` defaults outside `_ar_canvas_fit_transform`.  Both `DEFAULT_OVERLAY_TRANSFORM` and the JS fallback in `gallery_page.html` must mirror what the function returns.
  2. Re-introduce `uv_crop`.  The legacy mechanism is gone for a reason — it cropped the texture at the GPU sampler before chroma keying, which sliced off subjects that animated past the postcard's printed border.
  3. Skip `add_experience_to_gallery`'s `overlay_transform` write.  An older code path conditionally omitted `overlay_transform` from the manifest when scales matched defaults — that left no record of which canvas-fit version produced the entry, and `_migrate_legacy_entry` couldn't tell stale-from-fresh.

### 2026-04-27 — Every generated MP4 is mirrored to the flat `MP4s/` archive (DO NOT REGRESS)
- **Decision**: `utils.MP4S_FLAT_ARCHIVE_DIR` (= `<repo>/MP4s`) is a write-only flat archive of every `*_animation.mp4` ever generated.  After any video provider (Sora / Veo / Kling / Grok / Seedance) finishes and writes its MP4 into the canonical `Animations/<Product>/<slug>/` location, `_mirror_animation_to_mp4s_folder()` in `app.py` (around line 5470) calls `utils.mirror_animation_mp4_to_flat_archive()` to copy the file into `MP4s/` with a collision-resistant filename.  Failures are non-fatal (logged caption only) — the archive is best-effort.
- **Reason (user contract)**: "I want a folder called MP4s where any single animation that we've ever done on our software, the only the mp4 file for that animation is going to be placed inside of this MP4 folder.  Any animation generated still gets goals where it normally goes, but on top of that, the MP4 also only that file gets routed to the MP4s folder."  The canonical `Animations/` tree is structured (per-product, per-slug, with stage-refs / metadata / thumbnails) — great for the app, awkward for the user when they just want a flat scrollable directory of every animation they've ever made.  `MP4s/` is that flat view.
- **DO NOT**:
  1. Remove the mirror call from any video-generation provider's success path.  Every provider's success branch must mirror.
  2. Replace the mirror with a symlink — the user wants a real, portable MP4 file that survives the canonical directory being moved or renamed.
  3. Move the archive root.  `<repo>/MP4s` is hard-coded by user request.

### 2026-04-27 — Animation Idea Generator returns exactly 4 ideas in a 2×2 grid; preserves postcard subjects EXACTLY (DO NOT REGRESS)
- **Decision (authoritative)**: `ANIMATION_IDEA_GEN_SYSTEM` in `app.py` instructs the model to return JSON with exactly 4 idea objects, each with `title` / `hook` / `prompt`.  The user message is "Generate 4 animation directions for this specific artwork. Reference the actual visible subjects by what they look like."  The system prompt explicitly forbids creating new characters or re-imagining the scene — the prompt MUST describe the exact subjects visible in the postcard and how they animate.  `max_tokens=1600`, `temperature=1.1`.  UI renders in a 2-column × 2-row grid (`render_animation_idea_generator` around line 17175).
- **What this REPLACES**: the original "give me 3 ideas" prototype that produced top-to-bottom flat text and ideas that frequently re-imagined the postcard scene (replacing scuba divers with new characters, etc.).
- **DO NOT**:
  1. Drop back to 3 ideas.  User explicitly wants 4.
  2. Render in a single column or in 4 narrow columns — 2×2 grid stays.
  3. Soften the "describe exactly what's visible / never invent characters" rule.  This was the source of the "the animation completely changed the people" complaint.

### 2026-04-27 — Slogan Idea Generator: GPT-4o vision, 6 candidates with mixed tones, button-driven into `ar_finalize_slogan` (DO NOT REGRESS)
- **Decision**: `render_slogan_idea_generator(api_key, postcard_image, target_field_key, source_id)` in `app.py` wraps a `💬 Slogan Idea Generator` expander placed directly under the **Slogan text** textarea on the AR setup page (Step 1 — Finalize design, left column).  Click → vision call to `SLOGAN_IDEA_GEN_MODEL = "gpt-4o"` with `temperature=1.15` → 6 short Florida-souvenir-ready slogans rendered in a 2×3 grid, each with a one-line vibe descriptor.  Each idea has a "Use this slogan →" button that pushes the slogan text into the bound input via the standard pending-field-update plumbing (`get_pending_field_update_key(target_field_key)`); `apply_pending_field_update("ar_finalize_slogan")` is drained at the top of `render_ar_setup_page` so the value lands in the textarea on the very next rerun.  Stale detection: `source_id = str(marker_path)` so swapping postcards invalidates the cached ideas.
- **Reason (user contract)**: the user opened the feature request with "Sometimes it's hard for me to come up with slogans, so I'll go to Google and I'll search up... Florida snorkeling with manatees, slogan and I'll see what it gives me. ... I want to use either Claude or OpenAI's best model or Gemini's best model or X's best model, whatever it is that would come up with the best slogan related to the postcard."  GPT-4o was chosen because it's already vision-capable and the project's primary OpenAI key powers the Animation Idea Generator with the same model — keeps auth simple, no new SDK / dependency.
- **System-prompt guardrails (DO NOT WEAKEN)**: 2-6 words per slogan; play off the actual artwork (specific subjects, location, mood); G-rated / family-friendly (no profanity, innuendo, politics, copyrighted / trademarked phrases); Title Case unless ALL CAPS reads better; no emoji; vary tone across the 6 (one pun, one sweet, one retro, one cheeky, one classic, one bold).  These rules are what make the output retail-ready instead of generic "beach vibes" copy.
- **DO NOT**:
  1. Move the panel away from the slogan input.  The "right under slogan text or right above it" placement is what the user explicitly asked for.
  2. Drop the ideas count below 6 — the variety across tones is the value prop; fewer means the user has to regenerate more.
  3. Remove the `apply_pending_field_update("ar_finalize_slogan")` call at the top of `render_ar_setup_page`.  Without it, the "Use this slogan →" button has no effect on the textarea until the next interaction (a Streamlit pending-state pitfall).
  4. Hard-code the model.  `SLOGAN_IDEA_GEN_MODEL` is a module constant specifically so a future swap to Claude / Gemini / Grok stays one line.

### 2026-04-23 — Grok `expected_seconds` baseline restored to 4.5 × clip_secs (DO NOT REGRESS)
- **Decision**: Both `_PROVIDER_EXPECTED_SECS` (loading-card ETA) and the `_grok_typical` passed to `_poll_xai_video` use `max(45, int(4.5 * clip_secs))` for Grok.  At 15 s clip length this is 68 s — matching the user's observed 45-90 s baseline on a healthy xAI backend.  The previous `15 * clip_secs` formula (which produced 225 s for 15 s) was treating degraded-backend performance as normal and making the progress bar move too slowly.
- **Reason**: User baseline of 45-90 s for 15 s Grok clips is the calibration target.  If xAI is slow (backend regression), the progress bar will still advance at the "should-be-done" rate, which reads correctly to the user as "running long" rather than "running normally".  Overestimating the typical made the bar crawl even on healthy runs, reinforcing the "feels broken" loop.
- **Consequence**: if xAI publishes a new model or changes 15-s render time >30 % in either direction, re-calibrate this constant (not its formula).  The pre-flight caption formula at `_btn_est_secs` is intentionally mirrored — keep them in lock-step.

### 2026-04-21 — Video-generation loading card is a calibrated, human-phased experience (DO NOT REGRESS)
- **Decision**: Every background video-generation task carries an `expected_seconds` estimate plus `provider_label` / `job_label` metadata on the task record.  The progress bar follows an exponential curve that hits 86 % at `expected_seconds`.  Per-poll status messages are short, human, and phased ("Queued…", "Preparing your scene.", "Rendering frames — most of the wait.", "Encoding the MP4 — almost there.").  The loading card shows the provider + typical-duration subtitle at all times.
- **Reason**: the previous linear `elapsed / 600` progress curve hit only ~35 % after 3 min, so for a typical 3 min Grok job the bar had barely moved by the time the video landed — users assumed the tool was stuck and gave up.  The per-poll messages were raw API status strings ("status: pending") that didn't change for 2+ min during the biggest API wait, compounding the "feels broken" impression.
- **Per-provider `expected_seconds` defaults**: OpenAI Sora 180 s, Google Veo 180 s, xAI Grok 200 s, Kling 300 s, Seedance 240 s.  All sit slightly above median end-to-end time; overestimating makes the bar visibly slow if the job runs long, which reads correctly as "still working".  Underestimating re-creates the original symptom.
- **Source of truth for messages**: `_xai_human_phase_label(status, elapsed, typical)` in `app.py` for xAI; inline phase dicts + elapsed-ratio fallbacks inside the Sora / Veo / Kling poll loops.  The elapsed-ratio fallback is what keeps the message advancing even when the upstream API sticks on `pending` for minutes.
- **Consequence**: any new video-generation call site MUST pass `expected_seconds=` + `provider_label=` when calling `background_tasks.start_video_generation`; any new poll loop MUST use a phased-message template (don't paste raw API status into `emit_openai_status`).
