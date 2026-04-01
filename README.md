# postcard-tool

`postcard-tool` is a local Streamlit production tool for generating souvenir postcard artwork with the OpenAI image API and exporting a Photoshop-ready TIFF.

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
- `prompts.py` - Framing instruction, subject prompt presets, structured style categories, and built-in design templates
- `utils.py` - Filename generation, design/style template persistence, and metadata/history helpers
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
5. Generate the source artwork with OpenAI.
6. Crop, resize, validate, and export the final TIFF locally.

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

The app uses the selected recent image as the reference image for the OpenAI edit step, then runs the normal local postcard export pipeline on the returned source PNG.

The new result is saved into its own versioned generation folder, and the metadata records which prior image it came from.

## Generation Mode: Edit Existing

`Edit Existing` is for more direct fixes to a recent design.

In this mode you:

1. Select a recent source or final image from history.
2. Review a large preview of that image.
3. Enter direct edit instructions.
4. Apply the edit.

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
