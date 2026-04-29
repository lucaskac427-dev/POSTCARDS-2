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
- [x] Pre-publish despill pipeline (`chroma_pipeline.export_despilled_mp4`, SciPy + OpenCV fallback) (Apr 20)
- [x] MyWebAR-style tunable chroma controls (Key Color / Similarity / Smoothness / Spill) in `ar_plane_editor` with per-experience persistence (Apr 20)
- [x] Editor responsiveness pass: pause video in edit mode + Play/Stop button, slider `change`-event commits, drag guard in render handler (Apr 20)
- [x] Full-width AR plane editor (top-strip settings + full-container editor + bottom-strip publish) (Apr 20)
- [x] Start-AR overlay reliably dismissible on iOS Safari (touch-action, redundant listeners, early-defined `window.vizDismissStart`) (Apr 21)
- [x] Chroma shader `ready` uniform gate + `atomicStart` so subject + music appear together (no more "black box takes over screen") (Apr 21)
- [x] Audio no longer stutter-seeks to 0 on every `xrimageupdated` (gated on srcChanged) (Apr 21)
- [x] Video-generation loading card: calibrated progress curve (~86 % at expected mark), per-provider ETA subtitle, human-phased status messages for Sora / Veo / Kling / Grok / Seedance (Apr 21)
- [x] AR postcard audio actually audible on iOS Safari (priming unmuted-under-gesture with silent-WAV data URL, build `20260423-audio-unlock-1`) (Apr 23) — **SUPERSEDED below, silent-WAV failed**
- [x] AR audio unlock rewrite using the REAL overlay MP4 at volume=0.0001 (build `20260423-audio-unlock-2-snappy-switch`) — iOS now grants unmuted-autoplay privilege on every gesture (Apr 23)
- [x] AR audio routed through Web Audio API (`AudioContext` + `MediaElementAudioSourceNode`) so iOS silent-mode switch no longer mutes playback (build `20260423-audio-webaudio-bypass-1`) — this is the proven bypass YouTube / Spotify Web use (Apr 23) — **DID NOT FIX THE ISSUE, see revert below**
- [x] **REVERT**: Separate `<audio>` element + Web Audio graph + audio diag badge all removed.  Restored the baseline architecture where audio comes from the `<video>` element's own audio track, unlocked under the Start-AR gesture per-element (build `20260423-audio-via-video-element-revert`) — this was what worked in the original gallery before the separate-audio refactor broke it (Apr 23) — **STILL SILENT, see root-cause fix below**
- [x] **ROOT CAUSE FIX — AUDIO**: iOS Safari was revoking the unmuted-autoplay grant immediately after the Start-AR gesture because (a) the overlay `<video>` was constructed with `defaultMuted = true` and the HTML `muted=""` attribute, both of which cause the element to re-mute on every `.load()` call, and (b) the preload loop + `makeActive`'s wait-for-ready branch BOTH called `v.load()` after unlock, and `.load()` on iOS revokes the gesture-granted unmuted privilege.  Fix: removed both `defaultMuted` and `muted=""` attribute at construction (kept only JS `v.muted = true`), removed every `v.load()` call on overlay videos in the post-unlock code path.  Rule: **never call HTMLMediaElement.load() on an overlay video after Start-AR** — it permanently silences that element.  Build `20260423-preserve-ios-audio-grant` (Apr 23)  ✅ USER CONFIRMED WORKING
- [x] **ROOT CAUSE FIX — 6-SECOND RE-SCAN STALL**: `silence()` and `atomicStart()` were both calling `v.currentTime = 0`.  On iOS Safari, seeking a paused video evicts the buffer around the seek target if it's no longer in memory — dropping readyState 2→1 and forcing a 3-6 s network re-fetch every time the user returned to any card.  Fixed: removed ALL `currentTime = N` assignments post-unlock.  For looping animations, resuming from the paused position is imperceptible.  Phase 2 preload also upgraded to wait for `canplay` (readyState ≥ 3) instead of just play() resolve (readyState 2 — barely any buffer).  Build `20260423-no-seek-instant-switch` (Apr 23)
- [x] **ROOT CAUSE FIX — SLOW/MISSING CARDS (Bigfoot, dolphin pod)**: After removing `.load()` from the preload, the pass was replaced with only a `preload='auto'` hint which is insufficient on iOS — a paused video doesn't decode to readyState>=2 from a hint alone.  Additionally `makeActive`'s wait-for-ready branch no longer kicked a fetch for stalled videos.  Fix: (a) restored a staggered muted `v.play()→pause()` preload at 500ms+150ms*idx (NO `.load()`, muting temporarily without revoking privilege), (b) `makeActive`'s wait-for-ready branch now calls `v.play().catch()` to restart stalled decode — `playing` event fires → `atomicStart()` for instant start.  Build `20260423-instant-switch-v2` (Apr 23)
- [x] Fixed the audio watchdog RAF loop: was unconditionally muting EVERY video 60×/sec, which silenced the active card between `atomicStart`'s unmute and the next playback tick.  Now mutes only NON-active cards; active card's mute reflects user preference (Apr 23)
- [x] AR postcard switching feels instantaneous — added a staggered muted-play+pause loop 300 ms after Start-AR that drives every overlay video to `readyState >= 2`, so `makeActive` always takes the fast `atomicStart` path (Apr 23)
- [x] Grok submission payload slimmed: stage reference is resized to 1280×720 and JPEG-encoded at q=92 before base64/POST — ~15-25× smaller upload, 4-8 s saved per generation on residential uplink (Apr 23)
- [x] Reverted the "default to 4 s for fast iteration" duration change — user explicitly prefers 15 s as the default; `_FAST_ITER_DURATION_BY_PROVIDER` table removed, pre-flight warning banner removed (Apr 23)
- [x] Grok loading-card ETA recalibrated to the user's observed 45-90 s baseline (4.5 × clip_secs with 45 s floor) in both `_PROVIDER_EXPECTED_SECS` and `_grok_typical` (Apr 23)
- [x] Pre-flight wait-time banner + suffixed Generate button label so 15 s Grok clips stop feeling "stuck"; xAI poll interval tightened 5 s → 2 s (Apr 23)
- [x] **Animation Idea Generator** — GPT-4o vision returns exactly 4 ideas in a 2×2 grid; system prompt locks the output to subjects EXACTLY as visible in the postcard (no character invention, no scene re-imagining); each card has a one-click "Use this idea →" button (Apr 27)
- [x] **AR overlay aspect-ratio lock** — every video provider's stage ref renders 1280×720 horizontal; Grok payload resized + JPEG-encoded at the same target; `_ar_canvas_fit_transform()` computes the `overlay_transform` so the video fills the AR camera frame with no crop / no zoom (Apr 27)
- [x] **AR multi-postcard switching FINAL FIX** — replaced per-postcard `<video>` elements with a single shared `<video id="viz-shared-video">` element; iOS only ever needs ONE H.264 decoder slot, so 7 / 48 / 200-card galleries all behave identically.  `loadSlugIntoSharedVideo(slug)` swaps `src` + immediately calls `sharedVideo.play()` to kick the iOS first-frame decode (without it, `readyState` stalls at 1 forever); audio is intrinsically singular — impossible to bleed.  Build `20260427-shared-video-v2-playkick` (Apr 27)
- [x] **AR grace window cut to 400 ms** — `GRACE_MS = 400` (down from 3500); animations stop immediately on image lost unless re-engaged "super quickly".  `STALE_ACTIVE_MS = 500` allows competing image-found events to supersede grace-pinned cards (Apr 27)
- [x] **Manifest auto-migration** — `_migrate_legacy_entry()` strips legacy `uv_crop` and refreshes stale `overlay_transform` scales on every `rebuild_gallery_index()`; no manual republish needed (Apr 27)
- [x] **`MP4s/` flat archive folder** — every video provider's success path mirrors the generated `*_animation.mp4` into a flat repo-root archive via `mirror_animation_mp4_to_flat_archive()`; canonical `Animations/...` location is unchanged (Apr 27)
- [x] **Slogan Idea Generator** — GPT-4o vision panel under the AR setup page's Slogan text input; brainstorms 6 short souvenir-ready slogans with mixed tones (pun / sweet / retro / cheeky / classic / bold); each has a "Use this slogan →" button that pushes through `apply_pending_field_update("ar_finalize_slogan")` (Apr 27)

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
