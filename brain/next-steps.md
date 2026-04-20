# Next Steps

## Completed

### Core image pipeline
- [x] OpenAI `gpt-image-1.5` integration (new / variation / edit / masked edit)
- [x] Local crop → resize → TIFF export at 1410×1875 (postcard front), 300 DPI, LZW
- [x] Output validation (dimensions, DPI, format, mode, compression)
- [x] Versioned output folder naming (`base`, `base_v2`, ...)
- [x] Metadata JSON saved per generation (prompt, style, template, crop, paths, lineage)
- [x] Batch generation mode (2/4/6/8 variations)
- [x] Manual crop editor (horizontal/vertical offset, zoom, auto-revert)
- [x] Reference asset uploads (images, video frames, text files)
- [x] Microphone transcription for prompts (`gpt-4o-mini-transcribe`)

### Style / template system
- [x] 6 style categories, 32 style presets (each with description + rendering instructions)
- [x] 6 built-in design concept templates
- [x] Custom design templates (create/edit/delete, persist in `custom_templates.json`)
- [x] Custom style templates (separate from design templates)

### Product surfaces (Apr 17)
- [x] Postcard (1410×1875 @ 300 DPI, 4.7×6.25")
- [x] Sticker (1200×1500 @ 300 DPI artboard, die-cut min/max enforced)
- [x] Screen print (4200×4500 @ 300 DPI, 14×15")
- [x] Top-bar product switch + `_session_product_type()` + `primary_image_output_dir` + `video_output_dir_for_product`

### Postcard finalization
- [x] `postcard_back.py` — local back layout renderer (border, divider, address lines, postmark, serial, slogan region)
- [x] `slogan_art.py` — AI slogan graphic + procedural wordmark fallback + warp/placement controls
- [x] Masked in-paint slogan edit flow (`plan_front_slogan_edit` → `create_front_slogan_edit_mask`)
- [x] AI slogan cache (`AR_SLOGAN_CACHE_DIR`) to keep sliders snappy
- [x] QR badge via PSD template (`assets/qr_templates/scan_watch_template.psd`) with 9-zone + auto dead-space placement
- [x] `Live Products/Postcard Sea Life Line/<slug>/` finalized bundle: front/back TIFFs + component PNGs + animation MP4/WebM + metadata

### Video / AR animation
- [x] Five providers wired: Sora 2, Veo 3.1, Kling 2.6 Pro (JWT), Grok Video (REST), Seedance 2.0 (fal)
- [x] Chroma-key stage reference (Green/Blue/Red/Purple/Super light gray)
- [x] Motion / camera / loop / AR-safe / intense controls
- [x] Edit/extend: Sora remix via `video_id`, Veo 3.1 +8s extend, Grok +2–10s extend
- [x] Post: `stabilize_ar_video` (OpenCV + x264), `export_transparent_webm` (+HQ)
- [x] `background_tasks.start_video_generation` — thread-based runner with progress updates + 50-min timeout

### Director Prompt Builder
- [x] Record/upload briefing → cloud transcribe (OpenAI / Gemini) → `faster-whisper` fallback → `gpt-4o-mini` rewrite → auto-fill video prompt

### Audio workspace (Apr 18)
- [x] GPT-4o "audio director" analyzes video frames → JSON plan (scene, SFX, dialogue, music)
- [x] ElevenLabs TTS (`eleven_v3` / `eleven_multilingual_v2` / `eleven_flash_v2_5` / `eleven_turbo_v2_5`), SFX (`eleven_text_to_sound_v2`), Music (`client.music.compose`)
- [x] Mouth-timing detection (OpenCV Haar + motion fallback) + per-segment lipsync TTS
- [x] Multi-layer mixer (volume/EQ/reverb/pitch/pan/fades + master normalize + optional compressor) via FFmpeg
- [x] `mux_audio_into_video` to attach final audio to animation MP4

### AR publishing (Apr 13–19)
- [x] Single-project gallery at `AR OUTPUTS/vizualizer-ar/` (one QR, many experiences)
- [x] 8th Wall OSS runtime (A-Frame 1.5.0 + xrextras@1 + engine-binary@1) via CDN
- [x] Image-target generation via `@8thwall/image-target-cli` wrapped by `tools/ar/generate_image_target.mjs`
- [x] Client-side WebGL `chromakey-video` shader (BT.709, per-experience similarity/smoothness/spill)
- [x] Legacy alpha-WebM → keyed-MP4 migration via `tools/ar/rekey_gallery_overlays.py`
- [x] `viz_ar_plane_editor` Three.js custom component with OrbitControls + TransformControls
- [x] Preview mode: phone chassis + procedural room + "Start AR" landing + mute toggle (on-demand only)
- [x] Instant gizmo updates (no duplicate `st.rerun()`)
- [x] Cloudflare Pages deploy via `wrangler pages deploy` (auto project-create, `AR_PUBLIC_DOMAIN` override)
- [x] Gallery QR generation + `.deploy_state.json` caching of public URL
- [x] Two-step AR setup page (Finalize design → AR setup)
- [x] Library modal (`st.dialog`) accessible from footer pill — published list + previews + remove

### Folder reorganization (Apr 18)
- [x] `Designs/{Postcards,Stickers,Screen Prints,_user_uploads}` source root
- [x] `Animations/{Postcards,Stickers,Screen Prints,_transparent_cache}` video root
- [x] `Live Products/<product line>/<slug>/` finalized root
- [x] `AR OUTPUTS/vizualizer-ar/` gallery + `_staging/` + `.legacy-per-postcard-bundles/`
- [x] Legacy `outputs/`, `outputs_video/` preserved and still scanned by history loaders

### UI shell
- [x] Custom dark theme CSS (`inject_app_styles`) with `pt-*` class system
- [x] Top bar: Image / Video / Audio mode toggle + product switch + workspace pills + AR setup always-visible
- [x] Footer: Brand pill + Calm-mode pill + Library pill (Apr 18–19)
- [x] Boot animation, command palette (`pt-cmdk-*`), custom cursor
- [x] URL routing: `?mode=`, `?ws=`, `?pt=`, `?calm=`, `?library=`, `?page=`
- [x] Three-column layout for Image workspaces; full-width AR setup
- [x] Gallery, bookmarks, comparison (up to 4 designs), recent history

---

## P0 — Must do next

- [ ] Split `app.py` (17,400 lines) into route modules: `ui/{header,footer,library}`, `workspaces/{front,back,qr,png,ar,video,audio}`, `providers/{sora,veo,kling,grok,seedance}`, `state.py`
- [ ] Clean up dead `render_*` functions (`render_video_workspace_coming_soon`, `render_bookmarked_designs`, `render_ar_workspace_controls`, `render_ar_workspace_center_preview`)
- [ ] Sync `WORKSPACE_OPTIONS` with actual workspace constants (currently lists 3, real count is 5)
- [ ] Vendor 8th Wall runtime files under `node_modules/` or `assets/vendor/` so gallery doesn't depend on CDN uptime
- [ ] Add `.gitkeep` files + idempotent `ensure_storage()` for every new output root (`Designs/*`, `Animations/*`, `Live Products/*`, `AR OUTPUTS/*`)

## P1 — Should do soon

- [ ] Unit tests for `image_pipeline.py` (crop math, TIFF validation, sticker die-cut mask)
- [ ] Unit tests for `video_pipeline.py` (prompt builders, size resolution, chroma filter)
- [ ] Unit tests for `prompts.py` (prompt assembly, style preset lookups)
- [ ] Unit tests for `eightwall_publish.py` (slugify, manifest round-trip, rewrite_target_paths)
- [ ] Contract tests for `viz_ar_plane_editor` payload shape (runs in headless Chromium)
- [ ] Progress feedback for bulk PNG conversion
- [ ] Search / filter on design gallery (prompt, style, date, product type)
- [ ] Undo / versioning for custom template edits
- [ ] AR gallery purge / archive strategy (manifest → archive file when removed; soft delete)
- [ ] Better wrangler-not-installed UX (auto-install guidance, link to Cloudflare dashboard)
- [ ] Migration pass: collapse legacy `outputs/` + `outputs_video/` into `Designs/Postcards/` + `Animations/Postcards/` or mark read-only
- [ ] Provider fallback when any video model hits capacity (auto-retry on second provider if user opts in)

## P2 — Nice to have / future

- [ ] Multi-provider image routing (add Google Imagen or Stability as fallback)
- [ ] Wire Nano Banana as a real video provider when available
- [ ] Database backend for metadata (SQLite with FTS5) to replace JSON walks
- [ ] Background task queue (persistent across reruns; support resuming long AR publishes)
- [ ] Multi-user / team deployment (auth + per-user storage)
- [ ] Export presets (web-ready low-DPI, social crop, etc.)
- [ ] A/B comparison workflow for style presets on the same prompt
- [ ] Automated print-readiness checks (bleed, safe zone, color gamut, resolution)
- [ ] Template marketplace / sharing between projects
- [ ] Custom domain wizard for `AR_PUBLIC_DOMAIN` (Cloudflare DNS + SSL setup inside the app)
- [ ] Option B: pluggable AR runtime — swap 8th Wall for MindAR or WebXR image tracking without touching gallery HTML consumers
- [ ] Analytics: per-experience scan counts (via Cloudflare Workers) surfaced in the Library modal
