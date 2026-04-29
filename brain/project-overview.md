# Project Overview

## Current Product

A local Streamlit production app for designing, generating, finalizing, and deploying souvenir **postcards**, **stickers**, **screen prints**, and their AR animations. Every animation is published to a single self-hosted 8th Wall AR gallery at `vizualizeronline.com` so one QR code scans every live product in the catalogue.

## Capabilities

### Image / print generation
- **Single-surface artwork** via OpenAI `gpt-image-1.5` (single + batch up to 8 variations).
- **Product surfaces**: Postcard (1410×1875 @ 300 DPI, 4.7×6.25"), Sticker (1200×1500 @ 300 DPI, 4×5" artboard with die-cut min/max), Screen print (4200×4500 @ 300 DPI, 14×15").
- **Style system** — 44 scoped style presets across 9 design templates, each with per-style rendering instructions derived from the Florida souvenir reference shelf.
- **Design templates (9)** — `Modern Souvenir Poster`, `Realistic Nature & Wildlife`, `Linocut & Woodblock Print`, `Cinematic Digital Painting`, `3D Vacation Scenes with Humans`, `Vibrant Hero Digital Illustration`, `Graphic Editorial Poster`, `Vector Commercial Illustration`, `Soft Illustrated Painting`.  The global "no cartoon" ban is now **template-scoped**: `Vector Commercial Illustration` prompts explicitly welcome **polished adult-commercial cartoon mascot illustration** (Hawaiian-shirt shark, guitar-playing alligator, Bigfoot surfer — dimensional shading, painterly fills, confident clean line work, souvenir-shop mascot polish), while all other templates still strictly forbid preschool / 1930s rubber-hose / Saturday-morning-kids-TV / chibi big-eye / halftone-retro finishes.  The 48 bundled prompt presets are **rack-aligned to the physical 48-design Florida rack** the user is replicating, and are deliberately tilted toward the gaps the user didn't already have approved designs for — heavy on painterly stylized humans (pirate woman, beach pinup, jet-ski couple, yoga woman, mermaid, beach wedding, family day, pool couple, catamaran, snorkeler-with-turtle, paddleboarder-with-manatee) and graphic-editorial silhouettes (yoga solo + group, biker, surfer, Paradise-Found sailboat, flamingo gradient, Save-the-Turtles vintage-stamp), with a lighter cartoon-mascot slot (8 Vector slots) since the user already has ~26 approved cartoon designs.  All 48 use **best-seller generic-name fauna** only (turtle, shark, dolphin, alligator, manatee, flamingo, axolotl, octopus, Skunk Ape / Florida Bigfoot, pelican, plus one relatable pet dog — no obscure-species prefixes like "loggerhead / bottlenose / hammerhead / spoonbill / tarpon / goliath grouper"), hit strict per-animal quotas (Bigfoot 4, turtle 5, shark 4, dolphin 3, alligator 3, manatee 2, flamingo 2, pelican 2, octopus 1, axolotl 1, dog 1, mermaid 1), lock to **iconic vacation Florida** (beach, Miami / South Beach Art Deco, Key West, Everglades airboat, tiki, palm-lined coast — NOT mangrove-wildlife / salt-marsh / cypress-swamp documentary), and every preset carries an explicit **`ANIMATION FOCUS:`** line that names the primary animated element for the later AR loop.  Template distribution: 12 × `3D Vacation Scenes with Humans`, 8 × `Vector Commercial Illustration`, 7 × `Graphic Editorial Poster`, 7 × `Realistic Nature & Wildlife`, 5 × `Modern Souvenir Poster`, 4 × `Vibrant Hero Digital Illustration`, 3 × `Cinematic Digital Painting`, 2 × `Soft Illustrated Painting` = 48.  User-managed custom design/style templates still supported via `custom_templates.json`.
- **Prompt preset library** — 48 slogan-free Florida postcard concepts (painterly humans, graphic-editorial silhouettes, polished-adult cartoon mascots, painterly realistic wildlife, retro-pop Miami / Key West / Everglades scenes, text-poster cards) that auto-fill the design prompt AND snap the design template + style preset to the matching aesthetic.  Slogans are generated separately as transparent-PNG overlays.
- **Variation & edit modes** — Create variations (light/medium/major strength) and direct edits, both via OpenAI image edit API (including masked in-paint variant for slogan zones).
- **Manual crop control** — Post-generation crop overlay with horizontal/vertical offset, zoom, auto-crop revert.
- **Reference assets** — Attach images, videos (auto frame-extracted), and text files as generation context.
- **Metadata JSON** — Every generation saves a JSON with prompt, style, template, crop, paths, and lineage.

### Finalization (postcards)
- **Postcard back renderer** — fully local Pillow layout (border, inner fill, divider, address lines, postmark, serial, slogan region). No API.
- **Slogan art** — AI-generated transparent slogan graphic + procedural wordmark fallback; manual scale/offset/rotation/warp/spacing; independent front + back placement; click-to-place; masked in-paint edit flow.
- **QR badge** — PSD-template `SCAN & WATCH` badge, palette-matched from artwork, 9-zone + auto dead-space placement; badge + QR scale fixed for production consistency.
- **Finalized pair export** (Apr 18+) — writes to `Live Products/Postcard Sea Life Line/<slug>/`: `front.png`, `back.png`, `slogan.png`, `qr.png`, `animation.mp4`, `animation.webm`, `finalized_front.tiff` (1410×1875), `finalized_back.tiff` (1500×1950), `metadata.json`.

### Video / AR animation
- **Providers**: OpenAI Sora (`sora-2`), Google Veo (`veo-3.1`), Kling 2.6 Pro (`kling-v2-6-pro`, JWT auth), xAI Grok (`grok-imagine-video`), ByteDance Seedance 2.0 (`bytedance/seedance-2.0/image-to-video` via fal-client).
- **Asset types**: Postcard, Sticker, Screen print (per-surface stage reference + prompt shaping).
- **Controls**: chroma-key color (Green/Blue/Red/Purple/Super light gray), motion intensity, camera motion, duration, resolution, loop mode, AR-safe framing, intense AR animation, interactive breakout.
- **Edit / extend**: Sora remix via video_id, Veo 3.1 extend (+8s), Grok extend (2–10s).
- **Post-processing**: optional `stabilize_ar_video` (OpenCV template-match → affine → x264), transparent WebM export (`export_transparent_webm` / `_hq` — FFmpeg VP9 yuva420p).

### Audio workspace (Apr 18+)
- **ElevenLabs** TTS (`eleven_v3`, `eleven_multilingual_v2`, `eleven_flash_v2_5`, `eleven_turbo_v2_5`), SFX (`eleven_text_to_sound_v2`), Music (`client.music.compose`).
- **Auto "audio director"**: GPT-4o analyzes sampled video frames → returns scene description, SFX plan, dialogue guess, music mood.
- **Lipsync**: OpenCV Haar / motion-based mouth-timing detection → per-segment TTS lines → FFmpeg `adelay` mix.
- **Mixer**: per-layer volume/EQ/reverb/pitch/pan/fades; master normalize + optional compressor; `mux_audio_into_video` for final MP4.

### AR publishing (Apr 13+)
- **Single project gallery** at `AR OUTPUTS/vizualizer-ar/` — one Cloudflare Pages site hosts every experience; one QR code on every postcard.
- **8th Wall OSS stack** — A-Frame 1.5.0 + `xrextras@1` + `@8thwall/engine-binary@1` pulled via CDN; image-target generation via `@8thwall/image-target-cli` (Node, `tools/ar/generate_image_target.mjs`).
- **Single-stage client-side chroma key** (Apr 18 simplification, supersedes Apr 20 two-stage despill) — The gallery page applies a BT.709 `chromakey-video` fragment shader directly on the raw H.264 MP4 at playback. Shader logic is a clean binary `discard` inside the key ball + a narrow spill-suppression fade just outside — no neighbourhood voting, no colour-bleed. Material uses `transparent: false; alphaTest: 0.5` so mobile Safari treats it as opaque. Defaults `chroma_similarity=0.28 / chroma_smoothness=0.14 / chroma_spill=0.80` are tuned for AI-generated videos with saturated purple backdrops + chromatically-adjacent subjects (e.g. ocean under a purple key). All four values (`chroma_hex` + the three floats) are live-tuneable per experience in the editor and land in the manifest at publish. `chroma_pipeline.export_despilled_mp4()` still exists but is bypassed in the publish path (`_ar_prepare_despilled_overlay()` is an explicit no-op).
- **3D plane editor** — Streamlit custom component `viz_ar_plane_editor` (Three.js 0.160 + OrbitControls + TransformControls). Full-width canvas with a gizmo-based scale/offset/rotation rig, a floating MyWebAR-style chroma panel (Key Color + Similarity/Smoothness/Spill sliders + ▶ Play / ■ Stop button), and an on-demand Preview mode that renders a phone chassis inside a procedural room with a "Start AR" landing screen and mute toggle.
- **Cloudflare deploy** — `wrangler pages deploy` using `node_modules/.bin/wrangler`. Optional custom domain via `AR_PUBLIC_DOMAIN`.
- **Library modal** — footer pill "Library" opens an `st.dialog` listing all finalized designs with previews + remove button.

## Product / Media / Workspace matrix

| Media | Workspace | Function |
|-------|-----------|----------|
| Image | Front artwork | `render_front_artwork_controls` |
| Image | Postcard back | `render_postcard_back_workspace` |
| Image | QR integration | `render_qr_integration_workspace` |
| Image | PNG converter | `render_png_converter_workspace` |
| Image | AR setup (full width, 2-step) | `render_ar_setup_page` |
| Video | — | `render_video_workspace` |
| Audio | — | `render_audio_workspace` |

**Product types** (top bar): **Postcard**, **Sticker**, **Screen print**. Switched via `?pt=` query param and `_session_product_type()`. Product helpers: `is_sticker_product`, `is_screen_print_product`, `primary_image_output_dir`, `video_output_dir_for_product`.

**URL routing** (`render_app_header`): `?mode=Image|Video|Audio`, `?ws=front|postcard_back|qr|png|ar`, `?pt=Postcard|Sticker|Screen print`, `?calm=1`, `?library=1`, `?page=brand-lab`.

## Data / storage layout

```
Designs/
  Postcards/      {slug}/ → source PNG, TIFF, metadata, reference_assets/
  Stickers/       {slug}/ → same
  Screen Prints/  {slug}/ → same
  _user_uploads/
Animations/
  Postcards/      {slug}/ → stage ref, MP4, thumbnail, metadata
  Stickers/       {slug}/ → same
  Screen Prints/  {slug}/ → same
  _transparent_cache/      cached keyed WebMs
Live Products/
  Postcard Sea Life Line/
    {slug}/ → finalized_front.tiff, finalized_back.tiff, front.png, back.png,
              slogan.png, qr.png, animation.mp4, animation.webm, metadata.json
AR OUTPUTS/
  vizualizer-ar/
    index.html, manifest.json, qr.png, .deploy_state.json
    experiences/{slug}/
      overlay.mp4, image-targets/{slug}.json + 8th Wall target images
  _staging/                 intermediate uploads during AR setup
  .legacy-per-postcard-bundles/   archived pre-gallery experiences
outputs_audio/              ElevenLabs generations + mixed outputs
outputs/                    legacy (pre-folder-reorg postcard runs)
outputs_video/              legacy video runs
finalpostcarddesigns/       source .ai/.pdf final postcard design library
assets/ar_plane_editor/index.html        Three.js editor component
assets/qr_templates/scan_watch_template.psd
templates/ar/gallery_page.html           multi-marker gallery HTML
templates/ar/image_target_page.html      single-experience HTML (legacy)
tools/ar/generate_image_target.mjs       Node CLI wrapper
tools/ar/rekey_gallery_overlays.py       migrate legacy alpha WebMs → keyed MP4s
custom_templates.json                    persistent custom design + style templates
node_modules/                            Wrangler + 8th Wall CLI
```

## Primary runtime

| Component | File | Lines | Role |
|-----------|------|-------|------|
| Main app + UI | `app.py` | 17,574 | Streamlit shell, all workspaces, provider orchestration, session state, custom CSS, AR setup |
| Image pipeline | `image_pipeline.py` | 376 | Crop/resize/TIFF/PNG, sticker die-cut mask, validation |
| Video pipeline | `video_pipeline.py` | 948 | Model registry, stage refs, prompt builders, chroma filter, WebM/stabilizer |
| Audio pipeline | `audio_pipeline.py` | 921 | ElevenLabs TTS/SFX/Music, director analysis, lipsync, mixer, FFmpeg mux |
| Prompts | `prompts.py` | 1,135 | Framing, style categories/presets, design templates, builders |
| Slogan art | `slogan_art.py` | 1,744 | Slogan wordmark render + AI graphic prompt, placement/warp, front-slogan in-paint plan |
| Postcard back | `postcard_back.py` | 609 | 1500×1950 back renderer |
| QR integration | `qr_integration.py` | 880 | PSD template badge, 9-zone + auto placement |
| Design library | `design_library.py` | 405 | Final postcard design discovery, palette extraction |
| AR publishing | `eightwall_publish.py` | 1,759 | 8th Wall/Cloudflare gallery, image-target, finalize pair, chroma probe |
| Chroma pipeline | `chroma_pipeline.py` | 990 | Stage canvas prep, AI prompt builders, pre-publish despill MP4 (SciPy + OpenCV fallback) |
| Product specs | `product_specs.py` | 87 | Canonical dimensions + output roots for Postcard/Sticker/Screen print |
| Utilities | `utils.py` | 552 | Storage, paths, metadata, template I/O, history loaders |
| Background tasks | `background_tasks.py` | 151 | Thread-based video generation runner with progress updates |

## Environment variables

| Variable | Required | Purpose |
|----------|----------|---------|
| `OPENAI_API_KEY` | Yes | `gpt-image-1.5`, Sora, audio transcription, GPT-4o director |
| `GEMINI_API_KEY` | Optional | Veo 3.1, Gemini transcription |
| `XAI_API_KEY` | Optional | Grok Video + extensions |
| `KLING_ACCESS_KEY` + `KLING_SECRET_KEY` | Optional | Kling 2.6 Pro (JWT signed with PyJWT) |
| `FAL_KEY` | Optional | Seedance 2.0 (fal-client) |
| `ELEVENLABS_API_KEY` | Optional | Audio workspace (TTS, SFX, Music, lipsync) |
| `CLOUDFLARE_API_TOKEN` | Required for AR deploy | `wrangler pages deploy` non-interactive auth |
| `CLOUDFLARE_ACCOUNT_ID` | Optional | When the token has access to multiple accounts |
| `AR_PUBLIC_DOMAIN` | Optional | Custom base URL for gallery + QR (else `https://<project>.pages.dev`) |

## Key technologies

- **Streamlit** ≥ 1.33 — UI framework
- **OpenAI SDK** ≥ 1.0 — Images, videos (Sora), audio, chat
- **Google GenAI SDK** ≥ 1.0 — Veo 3.1
- **requests** — xAI Grok, Kling REST
- **PyJWT** ≥ 2.8 — Kling HS256 JWT
- **fal-client** ≥ 0.5 — Seedance
- **elevenlabs** ≥ 2.0 — TTS/SFX/Music
- **Pillow** ≥ 10 — all local image work
- **opencv-python** ≥ 4.8 — mouth detection, stabilizer, HQ WebM encode
- **numpy** ≥ 1.24 — image arrays
- **imageio** + `imageio-ffmpeg` — video I/O + bundled FFmpeg
- **PyMuPDF** ≥ 1.24 — .ai / .pdf rendering
- **rembg** ≥ 2.0 — background removal (used for stickers / staging)
- **faster-whisper** ≥ 1.1 — local transcription fallback
- **streamlit-image-coordinates** ≥ 0.2.2 — click-to-place
- **Three.js** 0.160 — AR plane editor component (CDN)
- **A-Frame** 1.5.0 + **@8thwall/xrextras** 1 + **@8thwall/engine-binary** 1 — AR runtime (CDN)
- **@8thwall/image-target-cli** + **sharp** — image-target generation (Node, via `node_modules/`)
- **wrangler** — Cloudflare Pages deploys
