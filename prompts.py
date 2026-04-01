from __future__ import annotations

from typing import Any

FRAMING_INSTRUCTION = (
    "Vertical composition, subject centered with safe margins, framed for "
    "cropping to a taller postcard format, no borders, no dead space, artwork only."
)

SOUVENIR_FOUNDATION = (
    "Create a commercially appealing souvenir-shop postcard image with a clear hero "
    "subject, strong readability from a gift-shop rack, edge-to-edge coverage, no "
    "mockup, no magazine cover, and no added text unless explicitly requested."
)

STYLE_CONSISTENCY_RULE = (
    "The selected visual style must clearly control the final rendering. Do not fall "
    "back to generic oil painting, loose hand-drawn sketching, or painterly brush "
    "textures unless the selected style explicitly calls for that look."
)

STYLE_CATEGORIES: dict[str, dict[str, dict[str, str]]] = {
    "Souvenir / Retail Styles": {
        "Classic Souvenir Postcard": {
            "description": (
                "Polished souvenir artwork with crisp detail, bright travel color, "
                "and a clean commercial print finish."
            ),
            "instructions": (
                "Use a polished commercial illustration finish, crisp edge definition, "
                "sunny travel-poster color, smooth gradients, readable focal hierarchy, "
                "and a clean airbrushed retail print feel with minimal visible texture."
            ),
        },
        "Bright Tourist Rack Style": {
            "description": (
                "Bold, high-energy tourist-rack art with loud color, graphic clarity, "
                "and instant shelf appeal."
            ),
            "instructions": (
                "Push bright saturated vacation colors, high contrast, simplified but "
                "strong forms, graphic readability, bold silhouettes, poster-like "
                "clarity, and energetic commercial appeal without painterly surfaces."
            ),
        },
        "Bold Travel Poster": {
            "description": (
                "Graphic poster art with large shape design, dramatic silhouettes, and "
                "screen-print-inspired travel energy."
            ),
            "instructions": (
                "Render with bold graphic shape language, limited but punchy color "
                "blocks, strong silhouette composition, posterized lighting, minimal "
                "surface texture, and a vintage-meets-modern travel poster finish."
            ),
        },
        "Vintage Florida Souvenir": {
            "description": (
                "Retro Florida travel art with sun-faded nostalgia, mid-century color, "
                "and a classic souvenir vibe."
            ),
            "instructions": (
                "Use a sun-faded retro palette, mid-century travel poster styling, "
                "gentle print grain, simplified shapes, nostalgic vacation atmosphere, "
                "and restrained texture rather than painterly brushwork."
            ),
        },
    },
    "Cartoon / Character Styles": {
        "Modern Cartoonish": {
            "description": (
                "Bold, clean, colorful character design with simplified forms and high "
                "visual energy."
            ),
            "instructions": (
                "Use clean contour lines, cel shading, punchy modern animation color, "
                "simplified shapes, expressive posing, bold character appeal, and zero "
                "painterly or sketchy texture."
            ),
        },
        "Playful Character Design": {
            "description": (
                "Friendly character-focused art with rounded forms, charm, and a polished "
                "animation-development feel."
            ),
            "instructions": (
                "Favor appealing rounded forms, playful expressions, soft but clean "
                "shape design, polished character-centric staging, controlled cel-style "
                "lighting, and a bright approachable finish."
            ),
        },
        "Cute But All-Ages": {
            "description": (
                "Charming and approachable without feeling babyish, with broad tourist "
                "appeal and polished simplicity."
            ),
            "instructions": (
                "Create approachable charm with simplified forms, warm friendly color, "
                "clean edges, soft stylization, tasteful sweetness, and a premium finish "
                "that still feels suitable for teens and adults."
            ),
        },
        "Animated Feature Film Style": {
            "description": (
                "Dimensional studio-animation styling with cinematic polish, appealing "
                "characters, and premium lighting."
            ),
            "instructions": (
                "Render with dimensional stylized realism, polished animated-film "
                "lighting, expressive character appeal, detailed but clean surfaces, "
                "cinematic staging, and a premium CG-inspired finish."
            ),
        },
        "Saturday Morning Cartoon Style": {
            "description": (
                "Exaggerated cartoon action with bold outlines, bright flat color, and "
                "high playful energy."
            ),
            "instructions": (
                "Use strong outlines, flat or lightly cel-shaded color, exaggerated "
                "action poses, lively expressions, simplified anatomy, and old-school "
                "cartoon energy without painted texture."
            ),
        },
        "Graphic Character Poster Style": {
            "description": (
                "Graphic character-poster art with sharp shapes, limited palette control, "
                "and strong poster readability."
            ),
            "instructions": (
                "Build the image from strong graphic shapes, intentional shadow masses, "
                "tight palette control, poster-style composition, punchy contrast, and a "
                "clean design-forward finish."
            ),
        },
    },
    "Realism Styles": {
        "Hyper Realistic": {
            "description": (
                "Photo-inspired realism with strong detail, natural lighting, and minimal "
                "stylization."
            ),
            "instructions": (
                "Aim for highly realistic detail, lifelike materials, natural anatomy, "
                "real-world lighting behavior, subtle texture fidelity, and a photographic "
                "finish with no illustration lines or painterly brush marks."
            ),
        },
        "Premium Wildlife Photography Look": {
            "description": (
                "Luxury wildlife-image realism with natural behavior, lens-like detail, "
                "and polished travel editorial quality."
            ),
            "instructions": (
                "Make it feel like premium wildlife photography: naturalistic detail, "
                "realistic environment lighting, lens-aware depth, clean focus handling, "
                "credible texture, and polished travel-editorial realism."
            ),
        },
        "Cinematic Realism": {
            "description": (
                "Dramatic film-still realism with cinematic lighting, atmosphere, and "
                "story-driven mood."
            ),
            "instructions": (
                "Use filmic lighting, controlled cinematic color grading, dramatic depth, "
                "believable realism, atmospheric perspective, and premium movie-poster "
                "intensity without shifting into painting."
            ),
        },
        "Bright Florida Daylight Realism": {
            "description": (
                "Crisp natural realism under bright coastal daylight with vibrant but "
                "believable color."
            ),
            "instructions": (
                "Use clear midday sunlight, crisp shadows, believable Florida water and "
                "sky color, realistic detail, bright clean atmosphere, and daylight "
                "naturalism instead of illustration texture."
            ),
        },
        "Golden Hour Coastal Realism": {
            "description": (
                "Warm coastal realism with golden-hour light, natural color, and an "
                "elevated vacation mood."
            ),
            "instructions": (
                "Render realistic warm sunset light, natural golden-hour reflections, "
                "soft atmospheric warmth, believable materials, and premium coastal "
                "vacation realism with minimal stylization."
            ),
        },
        "Underwater Documentary Realism": {
            "description": (
                "Natural underwater realism inspired by documentary imagery, with blue "
                "depth, sun rays, and marine clarity."
            ),
            "instructions": (
                "Use documentary-style underwater realism, blue-green light falloff, "
                "realistic water diffusion, marine particulate atmosphere, accurate "
                "underwater color behavior, and credible wildlife detail."
            ),
        },
    },
    "Stylized / Fantasy Styles": {
        "Fantasy Adventure": {
            "description": (
                "Heroic fantasy storytelling with dramatic scale, adventurous mood, and "
                "stylized spectacle."
            ),
            "instructions": (
                "Lean into epic fantasy-adventure mood, heroic scale, dramatic lighting, "
                "story-driven action, heightened atmosphere, bold imaginative staging, "
                "and polished digital fantasy art rather than painterly oil texture."
            ),
        },
        "Mythical Creature Style": {
            "description": (
                "Legendary-creature art with imaginative anatomy, magical presence, and a "
                "premium fantasy-poster finish."
            ),
            "instructions": (
                "Emphasize mythical-creature presence, imaginative anatomy, magical "
                "details, dramatic silhouette, premium fantasy poster energy, and a clean "
                "digitally rendered finish."
            ),
        },
        "Dreamy Tropical Fantasy": {
            "description": (
                "Luminous tropical fantasy with surreal color, dreamlike atmosphere, and "
                "vacation-world imagination."
            ),
            "instructions": (
                "Use luminous tropical color, dreamy haze, surreal but polished lighting, "
                "fantasy atmosphere, glowing accents, and an imaginative resort-paradise "
                "feeling without hand-painted roughness."
            ),
        },
        "Fictional Storybook Ocean": {
            "description": (
                "Narrative ocean-world illustration with decorative charm, storybook mood, "
                "and rich scene design."
            ),
            "instructions": (
                "Create a storybook-like ocean scene with decorative composition, gentle "
                "stylization, readable layered forms, whimsical narrative atmosphere, and "
                "a polished illustrated finish that is not sketchy or painterly."
            ),
        },
        "Epic Creature Poster": {
            "description": (
                "Blockbuster creature-poster drama with bold lighting, strong spectacle, "
                "and high-impact composition."
            ),
            "instructions": (
                "Push blockbuster poster intensity, dramatic lighting, large-scale creature "
                "presence, bold atmospheric effects, striking hero composition, and a "
                "premium high-impact finish."
            ),
        },
        "Whimsical Magic Realism": {
            "description": (
                "Elegant realism with subtle magical touches, playful surrealism, and a "
                "lightly enchanted mood."
            ),
            "instructions": (
                "Blend believable forms with restrained magical flourishes, whimsical "
                "lighting accents, graceful atmosphere, polished realism, and subtle "
                "surreal charm rather than painterly fantasy textures."
            ),
        },
    },
    "Premium / Mature Styles": {
        "Darker Luxury Ocean": {
            "description": (
                "Sophisticated deep-ocean luxury with rich contrast, moody color, and an "
                "expensive polished finish."
            ),
            "instructions": (
                "Use a deep refined palette, glossy premium lighting, rich marine blues, "
                "luxury-ad color grading, sleek surface control, and an upscale mature "
                "visual language."
            ),
        },
        "Minimal Premium Coastal": {
            "description": (
                "Refined coastal art with restrained palette, uncluttered composition, and "
                "a sleek upscale feel."
            ),
            "instructions": (
                "Favor restrained palette control, clean composition, selective detail, "
                "minimal clutter, elegant spacing within the full-bleed frame, smooth "
                "surfaces, and premium modern sophistication."
            ),
        },
        "High-End Travel Ad Style": {
            "description": (
                "Luxury travel-campaign aesthetics with pristine lighting, aspirational "
                "mood, and polished ad-photo energy."
            ),
            "instructions": (
                "Make it feel like a high-end travel advertisement: pristine lighting, "
                "aspirational atmosphere, premium retouched finish, glossy clarity, "
                "elevated composition, and polished commercial realism."
            ),
        },
        "Clean Polished Commercial": {
            "description": (
                "Smooth, versatile commercial artwork with crisp surfaces, premium clarity, "
                "and no rough illustration texture."
            ),
            "instructions": (
                "Use crisp commercial polish, smooth clean rendering, premium clarity, "
                "controlled saturation, strong product-adjacent appeal, and zero loose "
                "sketchiness or painterly brush texture."
            ),
        },
        "Premium Editorial Souvenir Look": {
            "description": (
                "Sophisticated editorial-style souvenir art with elevated color grading "
                "and a premium magazine-feature sensibility."
            ),
            "instructions": (
                "Blend souvenir appeal with editorial sophistication: tasteful composition, "
                "premium color grading, refined styling, upscale visual restraint, and a "
                "finished polished look suited to a premium travel feature."
            ),
        },
    },
}

STYLE_PRESETS: dict[str, dict[str, str]] = {
    style_name: {
        "name": style_name,
        "category": category_name,
        "description": style_details["description"],
        "instructions": style_details["instructions"],
    }
    for category_name, category_styles in STYLE_CATEGORIES.items()
    for style_name, style_details in category_styles.items()
}

BUILT_IN_DESIGN_TEMPLATES = {
    "Premium Florida Shark": (
        "Heroic shark-centered postcard concept with premium Florida tourism energy, "
        "clear focal subject, and strong shelf appeal."
    ),
    "Great White Split-Waterline": (
        "Split-waterline scene concept with dramatic above-and-below-water storytelling "
        "and a great white shark as the hero subject."
    ),
    "Playful Sea Life": (
        "Friendly multi-creature sea-life concept with lively motion, bright environment, "
        "and a welcoming tourist-friendly mood."
    ),
    "Funny Beach Character": (
        "Comedic beach-scene concept built around one clear personality or funny focal "
        "character in a sunny vacation setting."
    ),
    "Bigfoot Beach Comedy": (
        "Humorous Bigfoot-on-vacation concept with confident staging, strong character "
        "action, and tourist-souvenir humor."
    ),
    "Surfing Turtle Souvenir": (
        "Surfing turtle hero concept with strong action, readable silhouette, and vibrant "
        "coastal vacation energy."
    ),
    "Dolphin Friends Tropical": (
        "Dolphin-led tropical scene with companion sea life, clear paradise setting, and "
        "fresh vacation mood."
    ),
    "Manatee Florida Springs": (
        "Florida springs manatee concept with serene water, calm natural beauty, and a "
        "clear premium wildlife focus."
    ),
    "Premium Coastal Wildlife": (
        "Strong coastal-wildlife concept with premium scenic emphasis and a hero-subject "
        "approach suitable for a souvenir line."
    ),
    "Vintage Souvenir Postcard": (
        "Nostalgic vacation concept inspired by classic roadside souvenir imagery and "
        "timeless tourist appeal."
    ),
    "Bright Tourist Rack Style": (
        "Fast-reading souvenir concept built for a crowded tourist rack with a clear hero "
        "subject and immediate visual punch."
    ),
    "Slightly Stylized Realism": (
        "Scene concept that balances believable subject matter with approachable stylization "
        "and clear commercial readability."
    ),
    "Florida Lighthouse Coastal": (
        "Lighthouse-led coastal concept with scenic vacation atmosphere, ocean air, and "
        "clear regional identity."
    ),
    "Mountain Life Souvenir": (
        "Mountain-town souvenir concept with strong scenic depth, outdoor lifestyle cues, "
        "and travel-oriented charm."
    ),
    "Cute But All-Ages": (
        "Concept guidance for broad-appeal charm, approachable personality, and playful "
        "tourist-market friendliness without skewing too young."
    ),
    "Darker Luxury Ocean": (
        "Moody premium ocean concept with upscale atmosphere, refined palette direction, "
        "and a more mature souvenir angle."
    ),
    "Daytime Tropical Pop": (
        "Sunny tropical concept with clear daylight energy, vivid environment color, and a "
        "bright vacation-world setting."
    ),
    "Golden Hour Warmth": (
        "Warm golden-hour scene concept with inviting coastal light and a relaxed premium "
        "vacation feeling."
    ),
    "Underwater Blue Depth": (
        "Immersive underwater concept with deep blue atmosphere, marine depth, and a clear "
        "subsurface focal subject."
    ),
    "Clean Artwork Only": (
        "Keep the image strictly artwork-only with no signage, no frame elements, no faux "
        "print products, and no mockup presentation."
    ),
}

BUILT_IN_TEMPLATES = BUILT_IN_DESIGN_TEMPLATES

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
DEFAULT_STYLE_PRESET = "Classic Souvenir Postcard"
DEFAULT_STYLE_CATEGORY = STYLE_PRESETS[DEFAULT_STYLE_PRESET]["category"]
NO_TEMPLATE_LABEL = "No additional design template"
NO_CUSTOM_STYLE_TEMPLATE_LABEL = "No additional custom style template"
VARIATION_STRENGTH_LABELS = ["light changes", "medium changes", "major changes"]

VARIATION_STRENGTH_INSTRUCTIONS = {
    "light changes": (
        "Keep the current composition, subject identity, pose, palette direction, and "
        "overall style very close to the original. Apply only subtle requested changes."
    ),
    "medium changes": (
        "Preserve the recognizable subject, main framing, and overall design identity, "
        "but allow moderate changes to details, lighting, background elements, or mood."
    ),
    "major changes": (
        "Keep the result clearly related to the original image, but allow bold changes "
        "to styling, atmosphere, secondary elements, or composition emphasis as needed."
    ),
}


def get_prompt_preset_names() -> list[str]:
    return list(PROMPT_PRESETS.keys())


def get_style_category_names() -> list[str]:
    return list(STYLE_CATEGORIES.keys())


def get_style_names_for_category(category_name: str) -> list[str]:
    if category_name not in STYLE_CATEGORIES:
        raise KeyError(f"Unknown style category: {category_name}")
    return list(STYLE_CATEGORIES[category_name].keys())


def get_style_preset_names() -> list[str]:
    return list(STYLE_PRESETS.keys())


def get_style_preset_details(style_preset_name: str) -> dict[str, str]:
    if style_preset_name not in STYLE_PRESETS:
        raise KeyError(f"Unknown style preset: {style_preset_name}")
    return STYLE_PRESETS[style_preset_name]


def get_style_category_for_preset(style_preset_name: str) -> str:
    return get_style_preset_details(style_preset_name)["category"]


def get_builtin_template_names() -> list[str]:
    return list(BUILT_IN_DESIGN_TEMPLATES.keys())


def build_generation_prompt(
    design_prompt: str,
    style_preset_name: str,
    design_template_name: str | None = None,
    design_template_text: str | None = None,
    custom_style_template_name: str | None = None,
    custom_style_template_text: str | None = None,
) -> str:
    cleaned_prompt = design_prompt.strip()
    if not cleaned_prompt:
        raise ValueError("Please enter a design prompt or choose a prompt preset.")

    style_preset = get_style_preset_details(style_preset_name)
    prompt_lines: list[str] = [
        FRAMING_INSTRUCTION,
        f"Base souvenir logic: {SOUVENIR_FOUNDATION}",
    ]

    cleaned_design_template_text = (design_template_text or "").strip()
    if cleaned_design_template_text:
        template_label = design_template_name or "Selected design template"
        prompt_lines.append(
            "Subject/design template "
            f"({template_label}): {cleaned_design_template_text} "
            "Use this to guide concept, subject emphasis, or scene direction without "
            "overriding the selected visual style."
        )

    prompt_lines.append(f"Artwork request: {cleaned_prompt}")
    prompt_lines.append(
        "Visual style preset: "
        f"{style_preset['name']} [{style_preset['category']}]. "
        f"{style_preset['description']}"
    )
    prompt_lines.append(f"Style directives: {style_preset['instructions']}")

    cleaned_custom_style_text = (custom_style_template_text or "").strip()
    if cleaned_custom_style_text:
        style_template_label = custom_style_template_name or "Custom style template"
        prompt_lines.append(
            "Additional custom style template "
            f"({style_template_label}): {cleaned_custom_style_text}"
        )

    prompt_lines.append(STYLE_CONSISTENCY_RULE)
    return "\n".join(prompt_lines)


def build_variation_prompt(
    base_entry: dict[str, Any],
    variation_instructions: str,
    strength_label: str,
) -> str:
    cleaned_instructions = variation_instructions.strip()
    if not cleaned_instructions:
        raise ValueError("Please enter variation instructions.")

    if strength_label not in VARIATION_STRENGTH_INSTRUCTIONS:
        raise KeyError(f"Unknown variation strength: {strength_label}")

    prompt_lines = [
        FRAMING_INSTRUCTION,
        f"Base souvenir logic: {SOUVENIR_FOUNDATION}",
        "Use the provided image as the primary reference image.",
        "Create a variation of the existing artwork rather than a brand-new unrelated design.",
        f"Variation strength: {strength_label}. {VARIATION_STRENGTH_INSTRUCTIONS[strength_label]}",
    ]
    prompt_lines.extend(_build_base_context_lines(base_entry))
    prompt_lines.append(f"Requested variation changes: {cleaned_instructions}")
    prompt_lines.append(STYLE_CONSISTENCY_RULE)
    return "\n".join(prompt_lines)


def build_edit_prompt(base_entry: dict[str, Any], edit_instructions: str) -> str:
    cleaned_instructions = edit_instructions.strip()
    if not cleaned_instructions:
        raise ValueError("Please enter edit instructions.")

    prompt_lines = [
        FRAMING_INSTRUCTION,
        f"Base souvenir logic: {SOUVENIR_FOUNDATION}",
        "Use the provided image as the base artwork to edit.",
        "Preserve as much of the original composition, subject identity, style, and "
        "overall look as possible except for the requested edits.",
    ]
    prompt_lines.extend(_build_base_context_lines(base_entry))
    prompt_lines.append(f"Requested edit changes: {cleaned_instructions}")
    prompt_lines.append(STYLE_CONSISTENCY_RULE)
    return "\n".join(prompt_lines)


def summarize_style_preset(style_preset_name: str) -> str:
    style_preset = get_style_preset_details(style_preset_name)
    return (
        f"{style_preset['name']} [{style_preset['category']}]: "
        f"{style_preset['description']}"
    )


def serialize_style_catalog() -> dict[str, Any]:
    return STYLE_CATEGORIES


def _build_base_context_lines(base_entry: dict[str, Any]) -> list[str]:
    context_lines: list[str] = []

    original_prompt = str(base_entry.get("original_user_prompt", "")).strip()
    if original_prompt:
        context_lines.append(f"Original design prompt: {original_prompt}")

    original_style = str(base_entry.get("selected_style_preset", "")).strip()
    original_category = str(base_entry.get("selected_style_category", "")).strip()
    if original_style:
        if original_category:
            context_lines.append(
                f"Original style preset: {original_style} [{original_category}]"
            )
        else:
            context_lines.append(f"Original style preset: {original_style}")

    original_template = str(base_entry.get("selected_template_name", "")).strip()
    if original_template:
        context_lines.append(f"Original design template: {original_template}")

    return context_lines
