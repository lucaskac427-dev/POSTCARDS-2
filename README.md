# Vizualize

**Vizualize** (internal code-name `postcard-tool`) is a local Streamlit production tool for generating souvenir postcard artwork, sticker art, screen-print mockups, and AR animations with the OpenAI image API and exporting a Photoshop-ready TIFF.

## Brand

The product name is rendered everywhere from a single source of truth — `DISPLAY_TITLE` in `app.py`. The logo system (7 candidate icons, wordmark, monogram, lockup, animated boot signature, favicon) is built as inline SVG helpers in `app.py` (`mark_lens`, `mark_orbit`, `mark_prism`, `mark_eye`, `mark_gradient_v`, `mark_orbital_v`, `mark_infinity`, plus `wordmark()`, `monogram()`, `lockup()`, `signature_animation()`, `build_favicon_image()`).

Open the **Brand Lab** (click `Brand` in the top bar, or append `?page=brand-lab` to the URL) to preview every mark at multiple sizes, see the wordmark on light and dark glass, inspect each lockup, and click any icon card to see it live-placed in the top bar, boot screen, generation-orb slot, and browser tab.

To switch the canonical icon used by the top-bar lockup, change `BRAND_PRIMARY_ICON` near the top of `app.py` to any key in `BRAND_ICON_REGISTRY`.

The OpenAI API is used only for source image generation. Cropping, resizing, validation, and final TIFF export all happen locally with Pillow so the production output stays consistent.

## Final output specs

- 4.75 inches wide
- 6.25 inches high
- 300 DPI
- 1425 x 1875 pixels
- RGB
- TIFF output
- LZW compression
- No border
- No dead space
- No padding
- Artwork fills the entire canvas edge-to-edge

## Project files

- `app.py` - Streamlit UI, OpenAI image generation flow, batch workflow, style controls, previews, validation, and history
- `image_pipeline.py` - Local crop, resize, TIFF export, crop overlay preview, and output validation
- `postcard_back.py` - Local postcard-back layout renderer for the writable side, including the border, postmark, divider, slogan area, and serial code
- `prompts.py` - Framing instruction, subject prompt presets, structured style categories, and built-in design templates
- `qr_integration.py` - Local `SCAN & WATCH` QR badge renderer, color matching, nine-zone placement, and dead-space scoring
- `utils.py` - Filename generation, design/style template persistence, and metadata/history helpers
- `assets/qr_templates/scan_watch_template.psd` - PSD-based QR badge template used for the final `SCAN & WATCH` holder
- `custom_templates.json` - Persistent local custom design templates and custom style templates
- `requirements.txt` - Python dependencies
- `.env.example` - Environment variable template
- `outputs/` - Per-generation output folders containing source PNG files, final TIFF exports, and metadata JSON files

## Installation

1. Create and activate a virtual environment:

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

2. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

## Configure the OpenAI API key

The app reads the API key from `OPENAI_API_KEY`.

1. Copy the example file:

   ```bash
   cp .env.example .env
   ```

2. Edit `.env` and replace the placeholder value:

   ```env
   OPENAI_API_KEY=your_real_api_key_here
   ```

You can also export the variable directly in your shell instead of using a `.env` file.

## Run the app

Start the local UI with:

```bash
streamlit run app.py
```

## Workspaces

The app now has a top-level media switch:

1. `Image`
2. `Video`

`Image` contains the full production toolset built so far. `Video` starts the AR animation workflow for bringing postcard designs to life in MyWebAR-style experiences.

Image mode uses a three-zone production layout:

- Left rail: feature buttons and key settings for new designs, variations, edits, postcard backs, QR integration, and gallery access
- Center canvas: the active production workflow where generation, editing, slogan placement, backing, and QR export happen
- Right library: recent designs, gallery search, saved/bookmarked designs, and fast edit access

The project foundation is documented in `PROJECT_FOUNDATION.md` so locked specs and feature decisions are easy to preserve going forward.

## Video / AR animation workspace

The `Video` tab is built for animation assets that pair with the QR-enabled postcards.

It supports:

- Choosing `Postcard` or `Sticker` as the animation asset type
- Selecting a finished postcard front from final slogan exports or the original design library
- Uploading sticker artwork directly when `Sticker` is selected
- Enabling `Separate subject and background` for postcard animations so the subject layer and background layer can be animated independently and then recombined
- Selecting subject-layer sources directly from `SUBJECT IMAGES/`
- Selecting background-layer sources directly from `BACKGROUND IMAGES/`
- Creating a horizontal AR stage reference with the postcard centered
- Creating a horizontal AR stage reference with the uploaded sticker centered while preserving transparent cutout shape when available
- Filling the left and right side areas with a chroma-key color
- Chroma-key choices: `Green`, `Blue`, `Red`, and `Purple`
- Model choices: `Sora`, `Sora 2`, `Sora Pro`, `Nano Banana`, `VE03`, and `VE03.1`
- Duration choices for the animation job
- Motion intensity choices: `Subtle`, `Medium`, and `High`
- Camera motion choices: `None`, `Push in`, `Pan`, and `Float`
- Resolution choices based on the selected model
- Loop mode
- AR safe framing
- Intense AR Animation mode for bigger action emerging outside the postcard or sticker while keeping the tracking asset locked
- A prompt field for animation direction
- Microphone transcription for video, edit, and extension prompts
- A `Director Prompt Builder` that records or uploads a longer spoken creative brief, turns it into a polished production-ready animation prompt, auto-fills the animation prompt field, and lets you download the prompt as text
- A local Director Prompt Builder fallback using `faster-whisper`, so long audio briefings can still be transcribed when cloud transcription quota or connection issues block OpenAI/Gemini audio transcription
- A stage preview before generation
- An edit/extend section for completed animations
- A recent-animation list so saved videos can be selected for edit/extension later

The OpenAI-backed Sora options are wired through the official OpenAI Python SDK video API using `OPENAI_API_KEY`. `Sora` and `Sora 2` expose `720p`, which maps to the valid `1280x720` API size. `Sora Pro` exposes `720p` and `1080p`, with `1080p` mapped to the supported `1792x1024` pro size. `4K` remains reserved for future provider support because the current OpenAI Sora API size list does not expose a true 4K output.

The Google-backed Veo options are wired through the Google GenAI SDK using `GEMINI_API_KEY`:

- `VE03` uses `veo-3.0-generate-001`
- `VE03.1` uses `veo-3.1-generate-preview`

To enable Veo locally:

```bash
pip install -r requirements.txt
```

Then add this to `.env`:

```env
GEMINI_API_KEY=your_google_gemini_key_here
```

`Nano Banana` remains visible as a future provider option, but it is not wired as a video generation model in this tool yet.

When a video generation is running, the app shows a simple progress bar instead of a noisy status log.

The Director Prompt Builder saves uploaded or recorded briefings into `outputs_video/director_briefings/`. It first attempts cloud transcription when available, but if OpenAI/Gemini transcription fails because of quota or connection problems, it falls back to local Whisper transcription on your Mac. The first local fallback run may download a small speech model; after that, it can reuse the cached model.

Completed animations can be selected from the latest output panel or the recent-animation list. Sora/OpenAI videos with a saved video id can be remixed/edited or extended. Local MP4 upload editing is not enabled for this account-level workflow because OpenAI limits uploaded-video edits to eligible customers. Veo 3.1/Google videos with a saved Google video reference can be extended by another 8 seconds. Each remix or extension saves as a new folder in `outputs_video/` so the original animation is preserved.

For sticker animation, use a transparent PNG when possible. With `AR safe framing` on, the prompt tells the video model to keep the sticker's size, position, silhouette, cutout edge, proportions, and outer shape locked while only animating details inside it or effects emerging from it.

For postcard animation, layered mode now mirrors the split-image workflow:

- One animated subject-layer export saved into `SUBJECT VIDEOS/`
- One animated background-layer export saved into `BACKGROUND VIDEOS/`
- One final combined animation saved into `FINAL CONCEPT VIDEOS/`

Layered video mode keeps one animation prompt in the UI, then derives a subject-focused animation prompt and a background-focused animation prompt behind the scenes so the two clips still belong to the same postcard moment. After both provider jobs finish, the app composites the subject animation back over the background animation locally and saves the final combined MP4 as a separate production export.

Video exports save to:

```text
outputs_video/
  animation_folder/
    stage reference PNG
    generated MP4
    thumbnail PNG
    metadata JSON
```

Layered postcard video exports save to:

```text
SUBJECT VIDEOS/
  animation_folder/
    subject stage reference PNG
    subject animation MP4
    subject thumbnail PNG
    subject metadata JSON

BACKGROUND VIDEOS/
  animation_folder/
    background stage reference PNG
    background animation MP4
    background thumbnail PNG
    background metadata JSON

FINAL CONCEPT VIDEOS/
  animation_folder/
    final stage reference PNG
    final combined animation MP4
    final thumbnail PNG
    metadata JSON
```

The app also has these image workspaces:

1. `Front artwork`
2. `Postcard back`
3. `PNG converter`

`Front artwork` keeps the existing OpenAI image-generation workflow and now also includes the QR integration tool.

In `Front artwork > New design`, you can now enable `Separate subject and background` to build layered postcard art in three pieces:

- A transparent PNG containing only the hero subject
- A standalone PNG containing only the postcard background/environment
- The final locked postcard TIFF with both layers composited together

Layered mode keeps a single postcard concept prompt in the UI. The app then derives matching subject-layer and background-layer generation prompts behind the scenes so both exports still belong to the same postcard concept.

The app generates those layers separately, composites them locally, then runs the normal TIFF export pipeline on the combined result. The latest-run panel also shows separate previews for:

- Background PNG
- Subject PNG
- Composite source PNG
- Final TIFF

The subject PNG, background PNG, and final TIFF are all processed to the same postcard canvas size: `1425 x 1875 px` at `300 DPI`. The two prompts are also composed as matching pieces of one postcard scene so the subject layer can stack directly onto the background layer.

Layered mode now exports into three separate production roots instead of `outputs/`:

- `SUBJECT IMAGES/` for subject PNG layers
- `BACKGROUND IMAGES/` for background PNG layers
- `FINAL CONCEPT IMAGES/` for the composite-source working files, final TIFFs, and metadata

`Postcard back` is a fully local layout tool for the writable side of the postcard. It does not use the OpenAI image API.

`PNG converter` is a local utility for converting artwork into PNG files under `2 MB`. It has two selectors:

- `Select final postcard design to convert` lists final postcard design `.ai`, `.pdf`, `.tif`, and `.tiff` files from `finalpostcarddesigns/` or `Final Postcard Designs/`.
- `Select any created TIFF to convert` lists every created `.tif` / `.tiff` from `outputs/`, `outputs2/`, and the final postcard design library.

It also has two bulk buttons:

- `Convert all final designs to PNG`
- `Convert all created TIFFs to PNG`

Illustrator `.ai` conversion works when the file is saved with PDF compatibility. The converter saves into:

```text
PNG OUTPUTS/
  converted_design.png
```

The converter keeps the original pixel dimensions when possible. If the PNG is still larger than `2 MB`, it automatically applies optimized PNG compression, palette reduction, and only then smart downsizing until the file is under the limit.

The front artwork and postcard back now use different locked export sizes:

- `Front artwork`: `1425 x 1875 px` at `300 DPI` (`4.75 x 6.25 inches`)
- `Postcard back`: `1500 x 1950 px` at `300 DPI` (`5.00 x 6.50 inches`)

The postcard-back workspace keeps these fixed every time:

- Final size: `1500 x 1950`
- Resolution: `300 DPI`
- File type: `TIFF`
- Color mode: `RGB`
- Compression: `LZW`
- Border width: `0.125 inches`
- Address lines: fixed position and size
- Dotted divider: fixed position and size
- Postmark structure: fixed layout

The postcard-back workspace is now connected to your finished front-design library. It looks for files such as `P1.ai`, `P2.ai`, `P24.ai`, and so on inside:

- `Final Postcard Designs/`
- `finalpostcarddesigns/`

If a postcard has its own folder such as `finalpostcarddesigns/P2/` and that folder contains the original borderless TIFF artwork, the app will use that TIFF as the front-art source for slogan exports. If no folder-based TIFF exists yet, it falls back to the existing `.ai` design source.

When you select one of those postcard files, the app automatically:

- Pulls the postcard number and converts it to a serial like `P2 -> PC002`
- Renders a preview of the selected postcard
- Extracts the three dominant colors from that front design
- Uses those three colors for the postcard-back border automatically

The postcard-back workspace lets you change:

- Optional output project name
- The postmark location name
- The slogan text

The postcard-back workspace now auto-sets:

- The serial number
- The three border colors

When you enter a slogan on the postcard-back page, the app now uses that same slogan in two places:

- On the postcard back, inside the lower slogan area as the matching slogan graphic
- On the selected front postcard design as a separate transparent slogan graphic layered over the artwork without changing the original image itself

The main postcard-back action now creates a final paired export in `outputs2/`.

Each final export folder in `outputs2/` contains:

- One front TIFF with the slogan added
- One back TIFF with the same slogan
- One metadata JSON file

For the front TIFF, the app now:

1. Loads the original borderless postcard artwork and processes it to the locked front TIFF size.
2. Generates one or more transparent slogan graphic options with OpenAI using the slogan text, postcard palette, subject, layout mode, and spacing preset.
3. Places that same slogan graphic onto the front and back locally.
4. Preserves the original front artwork underneath while only adding the slogan layer.
5. Saves the paired front/back TIFF export.

The postcard-back workspace now includes a manual slogan editor:

- `Generate / refresh slogan art` to create the transparent slogan graphic
- Independent `Front controls` and `Back controls`
- Size
- Position
- Rotation
- Warp style and warp amount
- Click-to-place directly on the preview image
- Slogan layout mode
- Spacing preset
- Unlimited numeric text spacing inside the `Front controls` and `Back controls`
- Unlimited numeric line spacing inside the `Front controls` and `Back controls`
- Multiple slogan options per generation, with a picker to choose the one to use
- A `Download slogan PNG` button for saving the transparent slogan artwork by itself

The current slogan-editor settings and selected slogan option are saved into metadata so the placement is repeatable.

## QR integration

The `Front artwork` page includes a `QR integration` section for adding the final in-person scan marker to front postcard artwork.

The QR workflow is local and does not change the OpenAI generation pipeline:

1. Select a finished front source.
2. Upload the QR code image.
3. Let the app auto-match the badge colors from the selected artwork.
4. Choose `Auto dead-space` or one of the nine placement zones.
5. Preview the `SCAN & WATCH` badge on the artwork.
6. Export the QR-integrated front TIFF to `outputs2/`.

You can also turn on `Preview test QR` to see a temporary fake QR code in the badge before uploading the real QR asset. This is preview-only: production export still requires an uploaded QR code so fake scan codes do not accidentally end up in final print files.

By default, the QR tool prefers final slogan exports from `outputs2/`, so the QR badge is added after the slogan step. If no final slogan exports are available yet, it can also use the original postcard design library.

The QR placement options are:

- `Auto dead-space`
- `Top left`
- `Top center`
- `Top right`
- `Middle left`
- `Center`
- `Middle right`
- `Bottom left`
- `Bottom center`
- `Bottom right`

`Auto dead-space` scores those nine zones and chooses the quieter area so the QR badge is less likely to cover the main artwork. The badge holder uses the PSD template in `assets/qr_templates/scan_watch_template.psd`, recolors its three main color zones from the selected front artwork, replaces the placeholder QR with the uploaded QR, and automatically switches the outline/text treatment to white when the selected colors are very dark. The template reads `SCAN & WATCH` and `POSTCARDS COME TO LIFE`. QR exports use a fixed production size of `25` badge scale and `115` QR scale, with separate move controls for fine-tuning the badge position.

Each QR export folder in `outputs2/` contains:

- One QR-integrated front TIFF
- One PNG preview
- The uploaded QR code saved as a PNG
- One metadata JSON file with placement, palette, source-artwork, and validation details

## Generation modes

The UI now has a `Generation Mode` control with three production workflows:

1. `New`
2. `Create Variations`
3. `Edit Existing`

These modes share the same final export pipeline, so every finished postcard still ends as a Photoshop-ready TIFF at the required dimensions and resolution.

## Generation Mode: New

`New` keeps the original working workflow:

1. Enter or select the subject prompt.
2. Optionally add a design template.
3. Choose the style category and style preset.
4. Optionally add a custom style template.
5. Optionally attach reference assets.
6. Generate the source artwork with OpenAI.
7. Crop, resize, validate, and export the final TIFF locally.

### Reference assets for new designs

`New` mode now includes a `Reference assets` slot so a fresh design can build from existing inspiration.

You can attach:

- Image references
- Short video clips
- Text note files such as `.txt`, `.md`, `.json`, or `.csv`

The app handles them like this:

- Image references are used as visual reference images for the OpenAI image generation step.
- Video references are converted locally into still frames, and those frames are used as visual references.
- Text note files are added to the composed prompt as extra design guidance.

All uploaded reference assets are saved into the generation folder under `reference_assets/` so the run can be reviewed later.

### Microphone input for prompts

`New`, `Create Variations`, and `Edit Existing` each now include microphone input controls under their main prompt field.

Use them to:

- Record a short voice note directly in the browser
- Transcribe it with OpenAI speech-to-text
- Replace the current prompt text or append the transcript to it

If batch generation mode is off, the app creates one generation folder containing one source PNG, one final TIFF, and one metadata JSON file.

## Batch generation mode

When batch generation mode is on in `New` mode, the app lets you choose `2`, `4`, `6`, or `8` variations.

For each variation, the app:

1. Calls the OpenAI image API for a new source image.
2. Saves the source PNG locally inside the generation folder.
3. Applies the local crop/resize/export pipeline.
4. Saves a separate final TIFF in that same generation folder.
5. Validates the finished file and shows previews for every version.

The whole batch stays together in one versioned output folder.

## Generation Mode: Create Variations

`Create Variations` is for building on top of a recent design without starting over.

In this mode you:

1. Select a recent source or final image from history.
2. Preview the chosen base image.
3. Enter variation instructions describing what should change.
4. Choose a change strength:
   - `light changes`
   - `medium changes`
   - `major changes`
5. Generate a new related version.

You can also record variation instructions with the microphone controls instead of typing them manually.

The app uses the selected recent image as the reference image for the OpenAI edit step, then runs the normal local postcard export pipeline on the returned source PNG.

The new result is saved into its own versioned generation folder, and the metadata records which prior image it came from.

## Generation Mode: Edit Existing

`Edit Existing` is for more direct fixes to a recent design.

In this mode you:

1. Select a recent source or final image from history.
2. Review a large preview of that image.
3. Enter direct edit instructions.
4. Apply the edit.

You can also record edit instructions with the microphone controls instead of typing them manually.

The app uses the selected recent image as the base artwork, requests the edit from OpenAI, then processes the returned source image through the same local crop/resize/export pipeline.

The UI also includes an `Edit Area Selection (coming next)` section so the tool can grow into area-based editing later without changing the overall workflow now.

## Prompt building

Every generation request automatically prepends this framing instruction:

`Vertical composition, subject centered with safe margins, framed for cropping to a taller postcard format, no borders, no dead space, artwork only.`

The app then adds:

- Base souvenir-shop production logic
- The selected design template, if one is chosen
- Your subject prompt
- The selected style preset instructions
- The selected custom style template, if one is chosen

This keeps the subject idea and the visual look separate so styles do not all collapse into the same painterly feel.

When reference assets are attached in `New` mode, the app also adds reference guidance so the generated artwork can borrow from the uploaded visual ideas and written notes while still producing original souvenir artwork.

## Style system

The style system is organized into explicit categories so the postcard line can support many different looks across sharks, dolphins, turtles, Bigfoot, manatees, mountain scenes, fantasy creatures, and funny souvenir ideas.

### Souvenir / Retail Styles

- Classic Souvenir Postcard
- Bright Tourist Rack Style
- Bold Travel Poster
- Vintage Florida Souvenir

### Cartoon / Character Styles

- Modern Cartoonish
- Playful Character Design
- Cute But All-Ages
- Animated Feature Film Style
- Saturday Morning Cartoon Style
- Graphic Character Poster Style

### Realism Styles

- Hyper Realistic
- Premium Wildlife Photography Look
- Cinematic Realism
- Bright Florida Daylight Realism
- Golden Hour Coastal Realism
- Underwater Documentary Realism

### Stylized / Fantasy Styles

- Fantasy Adventure
- Mythical Creature Style
- Dreamy Tropical Fantasy
- Fictional Storybook Ocean
- Epic Creature Poster
- Whimsical Magic Realism

### Premium / Mature Styles

- Darker Luxury Ocean
- Minimal Premium Coastal
- High-End Travel Ad Style
- Clean Polished Commercial
- Premium Editorial Souvenir Look

Each style has:

- A category
- A short UI description
- Strong style instructions that control realism level, line quality, palette, finish, and mood

Examples:

- `Modern Cartoonish` pushes clean contours, cel shading, simplified shapes, and bold animation energy.
- `Hyper Realistic` pushes photo-inspired detail, natural lighting, realistic materials, and no illustration lines.
- `Fantasy Adventure` pushes heroic scale, dramatic lighting, and story-driven fantasy spectacle.
- `Premium Editorial Souvenir Look` pushes refined composition, elevated color grading, and a polished upscale finish.

## Design templates and custom style templates

`prompts.py` still includes reusable built-in design templates such as:

- Premium Florida Shark
- Great White Split-Waterline
- Funny Beach Character
- Bigfoot Beach Comedy
- Surfing Turtle Souvenir
- Dolphin Friends Tropical
- Vintage Souvenir Postcard
- Underwater Blue Depth
- Clean Artwork Only

These design templates guide subject matter, scene concept, and product-line ideas.

You can also manage two kinds of custom templates inside the app:

1. `Custom Design Templates`
2. `Custom Style Templates`

Use design templates for reusable subject or concept direction.

Use style templates for reusable rendering direction such as:

- crisp outlines
- documentary realism
- glossy premium lighting
- flat poster graphics
- soft animated-feature shading

This lets you mix a subject and a style cleanly. Example:

- Subject prompt: `Bigfoot walking on a beach sipping a margarita`
- Style preset: `Modern Cartoonish`
- Optional custom style template: `extra thick outlines, simpler shadow shapes, louder tropical palette`

Custom templates are stored locally in `custom_templates.json`.

## Gallery, bookmarks, and comparison

The top of the app now includes quick actions for:

- Opening the design gallery
- Switching between `New design`, `Variation`, and `Edit an existing design`

The design gallery includes:

- A full saved-design gallery
- Bookmark controls for strong designs
- A `Comparison` tab
- A direct `Edit this image` action on gallery cards so a saved design can be loaded straight into `Edit Existing`

The `Comparison` tab lets you choose up to four saved postcard designs and inspect them next to each other.

Bookmarked designs are also available from the clickable `Bookmarked designs` card in the header, which jumps directly to the bookmarked-designs section lower on the page.

## Manual crop control before final signoff

After each generation completes, the app shows a manual crop control panel for the latest run.

This panel lets you:

- See the source image with the postcard crop box overlaid
- See a live final export preview
- Move the crop left or right
- Move the crop up or down
- Zoom the crop slightly for better framing
- Switch back to auto crop
- Reset controls to the last saved crop settings

Crop changes do not distort the image. They only change which portion of the source image is used before the final resize to `1425 x 1875`.

Buttons:

- `Use Auto Crop` reverts to the default centered crop logic
- `Apply Manual Crop` saves the adjusted crop and re-exports the TIFF
- `Reset Crop` restores the controls to the currently saved crop settings

The saved metadata records the crop mode, offsets, zoom factor, and crop box for each exported version.

## How output folders and filenames are created

Every run creates its own dedicated folder inside `outputs/`.

The folder name is built from either:

- The user-entered `Project name / filename base`, or
- The prompt text if no project name is provided

Folder names are sanitized for safe filesystem use. If a folder already exists, the app creates a versioned folder name automatically instead of overwriting an earlier run. Example folder names:

- `outputs/bigfoot_margarita/`
- `outputs/bigfoot_margarita_v2/`
- `outputs/great_white_florida/`
- `outputs/dolphin_friends_tropical/`

Inside each folder, filenames are also sanitized and stay easy to read. Example file names:

- `bigfoot_margarita_v1_source.png`
- `bigfoot_margarita_v1.tiff`
- `bigfoot_margarita_v2_source.png`
- `bigfoot_margarita_v2.tiff`

This means each generation event has one folder, while single and batch outputs inside that folder still use clear versioned filenames.

## Where outputs and metadata are saved

All generated files are saved under `outputs/`, with one folder per generation event.

The structure now looks like this:

```text
outputs/
  design_folder/
    source PNG(s)
    final TIFF(s)
    metadata JSON
```

Each run saves:

- One generation folder
- Source PNG file(s) inside that folder
- Final TIFF file(s) inside that folder
- One metadata JSON file inside that folder
- Any saved `reference_assets/` files used for the run

Final paired exports from the `Postcard back` workspace save into `outputs2/` instead.

```text
outputs2/
  final_export_folder/
    front TIFF
    back TIFF
    metadata JSON
```

The metadata JSON includes:

- Original user prompt
- Final composed prompt sent to OpenAI
- Selected style preset
- Selected style category
- Selected style description
- Selected template and whether it was built-in or custom
- Selected custom template name if used
- Selected custom style template if used
- Batch count
- Timestamp
- Generation folder name and path
- List of files contained in the folder
- Output filenames and paths
- Source image filenames and paths
- Base image path when a variation or edit was created from an earlier design
- Generation mode used: `new`, `create_variations`, or `edit_existing`
- Variation instructions or edit instructions when applicable
- Change strength for variation runs
- Crop settings for each exported version
- Reference asset file names and paths for new runs that used uploaded references

The app also reads recent metadata files back into the UI so recent generations can be reviewed quickly.

## Recent image history and iteration workflow

The app reads recent generation metadata from the `outputs/` folders and makes it available in the UI for fast production work.

Recent image selection shows:

- Thumbnail preview
- Project or folder name
- Timestamp
- Prompt summary
- Whether the asset is a source image or final TIFF
- Style information when available

This makes it easy to:

- start a brand-new design
- build a variation from a promising recent image
- apply a direct edit to an existing design
- review where a version came from later

## How the local crop, resize, and export step works

After each source PNG is generated, `image_pipeline.py` performs the full production pipeline locally:

1. Opens the generated image
2. Converts it to RGB
3. Computes the target ratio as `1425 / 1875`
4. Center-crops width if the image is too wide
5. Center-crops height if the image is too tall
6. Resizes to exactly `1425 x 1875` using Lanczos resampling
7. Saves TIFF with `dpi=(300, 300)` and `compression="tiff_lzw"`
8. Reopens the finished TIFF and validates the production specs

The UI also shows a crop overlay on the source image so the postcard crop area is visible before final review, and the latest run can be manually re-cropped before final signoff.

## Using style presets effectively

The cleanest workflow is:

1. Choose or write the subject prompt
2. Optionally add a design template for concept help
3. Choose the style category
4. Choose the style preset
5. Optionally add a custom style template to refine the finish

This makes it easy to reuse the same subject across very different looks without rewriting the whole prompt every time.

## Photoshop verification

To verify the final TIFF in Photoshop:

1. Open the exported TIFF.
2. Go to `Image > Image Size`.
3. Confirm that Photoshop shows:
   - Width: `4.75 inches`
   - Height: `6.25 inches`
   - Resolution: `300 pixels/inch`

If those values are present, the export matches the required postcard spec.
