# postcard-tool

`postcard-tool` is a local Streamlit app for generating souvenir postcard artwork with the OpenAI image API and exporting a Photoshop-ready TIFF.

The app uses OpenAI only for the source image generation step. It then performs all crop, resize, and TIFF export work locally with Pillow so the final output stays consistent and repeatable.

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

- `app.py` - Streamlit UI and OpenAI image generation flow
- `image_pipeline.py` - Local crop, resize, and TIFF export pipeline
- `prompts.py` - Prompt framing, style defaults, and prompt presets
- `requirements.txt` - Python dependencies
- `.env.example` - Environment variable template
- `outputs/` - Saved source PNG files and final TIFF exports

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

The interface includes:

- A text box for the design prompt
- A prompt preset dropdown
- A style preset dropdown
- A generate button
- A preview of the generated source image
- A preview of the final processed postcard artwork
- A save/export status message
- An output path field

## How generation works

When you click the generate button, the app:

1. Loads `OPENAI_API_KEY` from the environment.
2. Prepends the required framing instruction:

   `Vertical composition, subject centered with safe margins, framed for cropping to a taller postcard format, no borders, no dead space, artwork only.`

3. Adds the built-in souvenir style defaults and your selected style preset.
4. Calls the official OpenAI Python SDK with:
   - `client.images.generate(...)`
   - `model="gpt-image-1.5"`
   - `size="1024x1536"`
   - `output_format="png"`
5. Saves the generated source image locally as a PNG inside `outputs/`.

## How crop, resize, and export works

After the source PNG is generated, `image_pipeline.py` processes it locally:

1. Opens the generated image.
2. Converts it to RGB.
3. Computes the target ratio as `1425 / 1875`.
4. Center-crops width if the image is too wide.
5. Center-crops height if the image is too tall.
6. Resizes the cropped image to exactly `1425 x 1875` pixels using Lanczos resampling.
7. Saves the final file as TIFF with:
   - `dpi=(300, 300)`
   - `compression="tiff_lzw"`

The final TIFF is written to `outputs/` and is ready for Photoshop.

## Photoshop verification

To verify the file in Photoshop:

1. Open the exported TIFF.
2. Go to `Image > Image Size`.
3. Confirm that Photoshop shows:
   - Width: `4.75 inches`
   - Height: `6.25 inches`
   - Resolution: `300 pixels/inch`

If those values are present, the export matches the required postcard spec.
