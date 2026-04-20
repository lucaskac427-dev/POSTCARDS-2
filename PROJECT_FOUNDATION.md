# Vizualize Foundation

This is the locked foundation for **Vizualize** (internal code-name `postcard-tool`) going forward.

## Brand

- The user-facing product name is **Vizualize** (intentional `z` spelling).
- The single source of truth for the display name is `DISPLAY_TITLE` near the top of `app.py`.
- All marks are inline SVG produced by helper functions in `app.py`:
  - Icons: `mark_lens`, `mark_orbit`, `mark_prism`, `mark_eye`, `mark_gradient_v`, `mark_orbital_v`, `mark_infinity` (all registered in `BRAND_ICON_REGISTRY`).
  - Type: `wordmark()`, `monogram()`, `lockup(icon=...)`.
  - Boot: `signature_animation()` drives the crystalline assembly wordmark.
  - Favicon: `build_favicon_image()` rasterizes a 128px orbital-V via PIL and is passed to `st.set_page_config(page_icon=...)`.
- To switch the canonical icon (top-bar lockup), update `BRAND_PRIMARY_ICON` near the top of `app.py`. Valid values are keys in `BRAND_ICON_REGISTRY`.
- Brand Lab: append `?page=brand-lab` to the URL (or click the `Brand` pill in the top bar) to preview every mark at multiple sizes, wordmarks on light + dark glass, all lockups, and live placement previews. Click an icon card to make that mark the preview target.
- Calm mode and `@media (prefers-reduced-motion: reduce)` both suppress the signature stroke-draw, ring sweep, and orbit spins — marks hold a stable filled state.

## Front Artwork

- Source artwork is generated with the official OpenAI image API.
- All crop, resize, validation, and final export processing stays local.
- Final front artwork export stays fixed at `1425 x 1875 px`, `300 DPI`, `RGB`, `TIFF`, `tiff_lzw`.
- Photoshop size must remain `4.75 x 6.25 inches`.
- Artwork stays full bleed with no border, padding, dead space, or mockup canvas.
- `Front artwork > New design` supports a layered mode that keeps one postcard concept prompt in the UI while still exporting separate subject and background layers behind the scenes.
- Layered mode must export three assets per version: transparent subject PNG, standalone background PNG, and final composited TIFF.
- The subject PNG, background PNG, and final composited TIFF must all share the same locked front artwork canvas size and postcard aspect ratio.
- The subject layer and background layer must be designed as matching parts of one postcard scene so they align cleanly when stacked together.
- Layered mode saves into three dedicated roots: `SUBJECT IMAGES/`, `BACKGROUND IMAGES/`, and `FINAL CONCEPT IMAGES/`.
- The final composited TIFF from layered mode still uses the same locked front artwork export spec and local crop/resize/validation pipeline.

## Postcard Back

- Postcard-back export stays fixed at `1500 x 1950 px`, `300 DPI`, `RGB`, `TIFF`, `tiff_lzw`.
- Photoshop size must remain `5.00 x 6.50 inches`.
- The postcard-back border, address lines, divider, stamp, serial placement, and current layout are considered locked.
- The border is `0.125 inches`.
- Serial codes are generated from postcard design numbers, such as `P2 -> PC002`.
- Backing colors are pulled from the selected front design palette.

## Final Slogan Pair

- Final paired slogan exports go to `outputs2/`.
- Each paired export contains the borderless front TIFF with slogan, the postcard-back TIFF with the same slogan art, and metadata.
- The original front artwork is preserved underneath the slogan layer.
- Slogan placement, scale, rotation, warp, line spacing, and text spacing remain manually adjustable for front and back.

## QR Integration

- QR integration lives in the Image workflow.
- The QR badge uses `assets/qr_templates/scan_watch_template.psd`.
- Badge text is `SCAN & WATCH` and `POSTCARDS COME TO LIFE`.
- Badge colors auto-match the selected front artwork palette.
- Badge production scale is fixed at `25`.
- QR production scale is fixed at `115`.
- Badge X/Y position remains manually adjustable.
- QR-integrated front exports go to `outputs2/` as `1425 x 1875 px`, `300 DPI`, `RGB`, `TIFF`, `tiff_lzw`.

## UI Direction

- The app should feel like a modern internal creative website: simple, visual, fast, and powerful.
- The top-level choice is `Image` or `Video`.
- `Image` contains all current working features.
- `Video` is the AR animation workspace for assets that pair with QR-enabled postcards.
- Image mode uses a three-zone layout: left feature/settings rail, center production workspace, and right recent/gallery panel.
- Image mode includes a `PNG converter` workspace that locally converts final postcard design `.ai`, `.pdf`, `.tif`, and `.tiff` files from `finalpostcarddesigns/` or `Final Postcard Designs/` into PNG files under `2 MB`.
- `.ai` conversion depends on the Illustrator file being saved with PDF compatibility.
- PNG converter has a second selector for every created `.tif` / `.tiff` from `outputs/`, `outputs2/`, and the final postcard design library.
- PNG converter has separate bulk buttons for all final design files and all created TIFF files.
- PNG converter exports save into `PNG OUTPUTS/` and may optimize, palette-reduce, or downsize only as needed to hit the size limit.

## Video / AR Animation

- Video outputs save in `outputs_video/`.
- The video stage reference is horizontal at `1792 x 1024`.
- Video mode supports `Postcard` and `Sticker` asset types.
- Postcard artwork is selected from the saved design library and centered on the stage reference.
- Sticker artwork is uploaded directly and centered on the stage reference while preserving transparent cutout shape when available.
- The left and right side areas use a solid chroma-key color for MyWebAR-style keying.
- Chroma-key options are `Green`, `Blue`, `Red`, and `Purple`.
- OpenAI Sora options use the official OpenAI Python SDK Video API through `OPENAI_API_KEY`.
- Video prompts include motion intensity, camera motion, loop mode, and AR-safe framing controls.
- Video prompts include microphone transcription support.
- Video includes a Director Prompt Builder that records or uploads a longer spoken brief, rewrites it into a polished animation prompt, auto-fills the existing Video prompt field, and allows downloading the prompt text.
- Director Prompt Builder audio is saved into `outputs_video/director_briefings/` and has a local `faster-whisper` fallback so long briefings can still become typed prompts when OpenAI/Gemini audio transcription is blocked by quota or connection issues.
- Intense AR Animation mode allows bigger action outside the design/sticker frame while the asset itself remains locked when AR-safe framing is on.
- Saved animations can be selected later from the recent-animation list for supported edit/extension workflows.
- Sora/OpenAI videos with saved video ids can be remixed/edited or extended. Local MP4 upload editing is not enabled in this tool because OpenAI limits uploaded-video edits to eligible customers. Veo 3.1/Google videos with saved Google video references can be extended by 8 seconds.
- With `AR safe framing` on for stickers, the sticker size, position, silhouette, cutout edge, proportions, and outer shape must remain locked while only interior details/effects animate.
- `Sora` and `Sora 2` use the supported `1280x720` output size. `Sora Pro` can also use the supported `1792x1024` pro size.
- `VE03` and `VE03.1` are wired through the Google GenAI SDK using `GEMINI_API_KEY`.
- `VE03` uses `veo-3.0-generate-001`.
- `VE03.1` uses `veo-3.1-generate-preview`.
- Nano Banana remains a visible future option, but it is not wired as a video generator.
