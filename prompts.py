from __future__ import annotations

FRAMING_INSTRUCTION = (
    "Vertical composition, subject centered with safe margins, framed for "
    "cropping to a taller postcard format, no borders, no dead space, artwork only."
)

STYLE_FOUNDATION = (
    "Florida/coastal/tourist aesthetic, vibrant, clean, high contrast, slightly "
    "stylized realism, commercially appealing, retail-ready, not childish unless "
    "explicitly requested, not a mockup, not a magazine cover."
)

STYLE_PRESETS = {
    "Souvenir Shop Classic": (
        "Polished premium souvenir art, sunlit coastal color, clean focal subject, "
        "crisp detail, and a premium retail postcard finish."
    ),
    "Retro Coastal Poster": (
        "Vintage-inspired Florida travel art, bold shapes, punchy coastal colors, "
        "graphic clarity, and a refined souvenir-poster look."
    ),
    "Tropical Wildlife Spotlight": (
        "Hero subject emphasis, bright tropical atmosphere, vivid water and sky, "
        "clean separation of forms, and premium wildlife souvenir appeal."
    ),
    "Sunset Drama": (
        "Warm sunset glow, saturated blues and oranges, dramatic lighting, sharp "
        "contrast, and elevated gift-shop-ready artwork."
    ),
}

PROMPT_PRESETS = {
    "Bigfoot walking along a Florida beach sipping a margarita": (
        "Bigfoot walking along a Florida beach sipping a margarita"
    ),
    "Great white shark premium Florida souvenir postcard": (
        "Great white shark premium Florida souvenir postcard"
    ),
    "Surfing turtle Florida souvenir postcard": (
        "Surfing turtle Florida souvenir postcard"
    ),
    "Dolphin with sea friends in a fresh tropical environment": (
        "Dolphin with sea friends in a fresh tropical environment"
    ),
    "Blank custom prompt": "",
}

DEFAULT_PROMPT_PRESET = "Blank custom prompt"
DEFAULT_STYLE_PRESET = "Souvenir Shop Classic"


def get_prompt_preset_names() -> list[str]:
    return list(PROMPT_PRESETS.keys())


def get_style_preset_names() -> list[str]:
    return list(STYLE_PRESETS.keys())


def build_generation_prompt(design_prompt: str, style_preset_name: str) -> str:
    cleaned_prompt = design_prompt.strip()
    if not cleaned_prompt:
        raise ValueError("Please enter a design prompt or choose a prompt preset.")

    if style_preset_name not in STYLE_PRESETS:
        raise KeyError(f"Unknown style preset: {style_preset_name}")

    return "\n".join(
        [
            FRAMING_INSTRUCTION,
            f"Style defaults: {STYLE_FOUNDATION}",
            f"Style preset: {STYLE_PRESETS[style_preset_name]}",
            f"Artwork request: {cleaned_prompt}",
        ]
    )
