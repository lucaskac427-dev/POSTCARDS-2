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

ADULT_SOUVENIR_AUDIENCE_RULE = (
    "Target adult tourist-shop buyers rather than small children. Favor mature souvenir-rack "
    "appeal, regional charm, polished scenic storytelling, and collectible print quality. "
    "Avoid babyish mascot energy, toy-like proportions, preschool-book cuteness, or childish "
    "greeting-card styling unless the prompt explicitly asks for a playful cartoon direction."
)

BACKGROUND_SPECIFICITY_RULE = (
    "The setting must be specific to the concept instead of defaulting to a generic beach, generic "
    "sunset, or generic blue-water backdrop. Build place-specific atmosphere, lighting, props, "
    "flora, architecture, shoreline details, weather, or travel cues so different prompts produce "
    "meaningfully different backgrounds."
)

RACK_REFERENCE_RULE = (
    "Aim for the feel of strong tourist-rack postcards: mature vacation appeal, memorable regional "
    "identity, scene-specific storytelling, tasteful print character, and premium shelf readability."
)

SCREEN_PRINT_PHYSICAL_SPEC = (
    "Physical print plate: 14 in × 15 in @ 300 DPI → 4200 × 4500 px. Optimize for screen printing: "
    "clean separations-friendly shapes, stable flat color, crisp edges, and production-ready detail "
    "that will survive halftones and large ink areas."
)

SCREEN_PRINT_MERCH_CONTEXT = (
    "Merchandising context: limited-run poster or apparel separations for a souvenir print shop — "
    "not a rack postcard. Avoid stamp perforations, mailed-postcard UI, or mail-format framing unless the user asks."
)

STICKER_PHYSICAL_SPEC = (
    "Physical sticker artboard: 4 in × 5 in @ 300 DPI → 1200 × 1500 px canvas. "
    "STICKER SIZING RULE: The actual sticker artwork must be SMALLER than the artboard. "
    "Maximum sticker size: 3.75 in × 4.75 in. Minimum sticker size: 3.5 in × 4.5 in. "
    "The sticker must be centered on the 4 × 5 artboard with visible margin on ALL sides. "
    "The sticker artwork must NEVER touch or extend to the edges of the canvas — there must "
    "always be a clear gap of background color between the sticker border and the canvas edge. "
    "Optimize for die-cut sticker production: bold artwork that reads clearly at small size, "
    "vivid colors, clean edges suitable for contour cutting, and a composition that works "
    "as a standalone graphic."
)

STICKER_FULL_FIT_WITHIN_DIE_RULE = (
    "COMPOSITION — FULL FIT (NON-NEGOTIABLE): The ENTIRE design must fit completely INSIDE "
    "the chosen sticker shape (circle or square). Nothing important may be cropped, clipped, "
    "or cut off by the die-cut edge. "
    "Keep a generous INNER SAFE MARGIN: place all main subjects (animals, people, faces, "
    "characters, text, logos, focal objects) well inside the shape — at least ~8–10% inset "
    "from the circular or square outline — so heads, limbs, tails, and typography are never "
    "touching or crossing the sticker boundary. "
    "FORBIDDEN: split scenes where half the art sits outside the shape, subjects half-in/half-out, "
    "faces or bodies sliced by the edge, stacked panels that overflow the single die outline, "
    "or any composition where the crop would amputate a main subject. "
    "If the scene is busy, scale down or simplify so EVERYTHING readable fits wholly within "
    "one unified sticker silhouette with breathing room at the edge."
)

STICKER_MERCH_CONTEXT = (
    "Merchandising context: souvenir die-cut sticker for a gift shop or tourist destination — "
    "not a postcard or poster. The design should feel collectible and eye-catching at sticker scale."
)

STICKER_SHAPE_OPTIONS = ["Circle", "Square"]

STICKER_TRANSPARENT_BG_RULE = (
    "BACKGROUND RULE: The image will be generated with a transparent background via the API. "
    "Do NOT render any background, ground plane, shadow, gradient, or environment behind the "
    "sticker shape. The sticker artwork is the ONLY visible element — everything outside the "
    "sticker boundary must be empty/transparent. Keep all design elements strictly inside the "
    "sticker shape with clean, well-defined edges suitable for die-cut production. "
    "All opaque artwork must respect the same inner safe margin as COMPOSITION — FULL FIT so "
    "nothing is lost at the die edge."
)


def _sticker_shape_instruction(sticker_shape: str | None) -> str:
    shape = (sticker_shape or "Circle").strip()
    if shape == "Square":
        return (
            "STICKER SHAPE — SQUARE ONLY (STRICT): The die-cut outline must be a SINGLE "
            "square with slightly rounded corners — one continuous outer edge only. "
            "All artwork must stay inside that square. "
            "FORBIDDEN: double squares, figure-eight, two merged shapes, stacked panels, "
            "split layouts, or any outline that is not one simple square. "
            "Do NOT use a circle, oval, or freeform blob."
        )
    return (
        "STICKER SHAPE — CIRCLE ONLY (STRICT): The die-cut outline must be a SINGLE "
        "perfect circle — one continuous circular edge only. "
        "All artwork, borders, and text must stay inside that one circle. "
        "FORBIDDEN: figure-eight, peanut, double circle, two overlapping circles, "
        "stacked circles, vertical pairs of circles, hourglass, split lobes, or any "
        "outline that is not exactly one simple circle. "
        "Do NOT use a square, rounded rectangle, oval, or freeform shape."
    )


def _rack_or_browse_line(product_type: str | None) -> str:
    pt = (product_type or "").strip()
    if pt == "Screen print":
        return SCREEN_PRINT_MERCH_CONTEXT
    if pt == "Sticker":
        return STICKER_MERCH_CONTEXT
    return f"Rack reference: {RACK_REFERENCE_RULE}"


def _physical_spec_line(product_type: str | None, sticker_shape: str | None = None) -> str | None:
    """Return the product-specific physical spec, or None for Postcard (handled elsewhere)."""
    pt = (product_type or "").strip()
    if pt == "Screen print":
        return SCREEN_PRINT_PHYSICAL_SPEC
    if pt == "Sticker":
        parts = [
            STICKER_PHYSICAL_SPEC,
            STICKER_FULL_FIT_WITHIN_DIE_RULE,
            _sticker_shape_instruction(sticker_shape),
            STICKER_TRANSPARENT_BG_RULE,
        ]
        return "\n".join(parts)
    return None


HUMAN_ILLUSTRATION_ONLY_RULE = (
    "Human figures — strict stylization (non-negotiable): Every person must read as designed "
    "illustration or character art — travel poster, editorial illustration, animation-style, or "
    "print souvenir graphics — matching the selected style preset. Do NOT use hyper-realistic "
    "digital painting, airbrushed commercial illustration, or 'almost photo' rendering: no pin-up "
    "or magazine-cover flesh, no volumetric 3D body shading that copies photography, no skin sheen "
    "and muscle highlights like a beach photoshoot, no anatomically perfect model proportions with "
    "painterly skin. Simplify the figure: clearer graphic shapes, readable silhouette, stylized "
    "features, poster-like or flatter light on faces and bodies; avoid micro-detail and "
    "photographic falloff on people. Never photorealistic photos, phone snapshots, or stock-photo "
    "humans. Scenery and props may be rich; humans must look intentionally illustrated, not like a "
    "traced or re-lit photo of a real person."
)

STYLE_CONSISTENCY_RULE = (
    "The selected visual style must clearly control the final rendering. Do not fall "
    "back to generic oil painting, loose hand-drawn sketching, or painterly brush "
    "textures unless the selected style explicitly calls for that look. "
    "Exception — human figures: the human-figure stylization rule takes precedence. "
    "Stylized character illustration, poster-flat treatment, graphic shapes, or controlled "
    "designed paint for people is required; do not use this rule to justify photographic or "
    "hyper-rendered digital-painting flesh on humans."
)

DESIGN_TEMPLATE_AND_STYLE_LOCK = (
    "Mandatory: The design-template direction and style-preset instructions in this prompt are "
    "binding together with your artwork request. Apply all of them as one unified brief — do not "
    "ignore, override, or water down the template or preset."
)

STYLE_CATEGORIES: dict[str, dict[str, dict[str, str]]] = {
    "Rack Souvenir / Mature Retail": {
        "Rack Postcard Editorial": {
            "description": (
                "Adult-oriented souvenir rack styling with scenic specificity, polished print feel, "
                "and elevated travel-poster/editorial balance."
            ),
            "instructions": (
                "Blend mature souvenir-rack appeal with scenic editorial polish. Use concept-specific "
                "background storytelling, clean printed detail, tasteful texture, varied destination mood, "
                "and a collectible postcard finish that feels made for adult travelers."
            ),
        },
        "Vintage Linen Souvenir": {
            "description": (
                "Classic linen-postcard energy with sun-faded color, print warmth, and grown-up retro charm."
            ),
            "instructions": (
                "Use vintage linen postcard influence, warm faded inks, soft print grain, mature vacation "
                "nostalgia, destination-specific scenery, and refined retro travel-card styling rather than "
                "childlike illustration."
            ),
        },
        "Airbrushed Coastal Rack": {
            "description": (
                "Clean coastal souvenir art with subtle airbrush smoothness, bright destination color, and "
                "adult gift-shop appeal."
            ),
            "instructions": (
                "Use smooth coastal airbrush-inspired rendering, crisp silhouettes, polished travel color, "
                "regional specificity, readable scenic layering, and a retail postcard look that feels nostalgic "
                "but not childish."
            ),
        },
        "Sun-Faded Scenic Travel Poster": {
            "description": (
                "Mature scenic travel-poster styling with weathered vacation charm and strong postcard-rack clarity."
            ),
            "instructions": (
                "Lean into mature scenic travel-poster design, sun-faded vacation color, strong landscape identity, "
                "tasteful print wear, and destination-led composition with minimal juvenile energy."
            ),
        },
        "Premium Destination Print": {
            "description": (
                "Sophisticated tourist-rack print styling with refined color, scenic drama, and premium collectible appeal."
            ),
            "instructions": (
                "Create an upscale souvenir print look with specific destination storytelling, refined palette control, "
                "premium print polish, scenic depth, and adult collector appeal."
            ),
        },
    },
    "Souvenir / Retail Styles": {
        "Classic Souvenir Postcard": {
            "description": (
                "Polished souvenir artwork with crisp detail, bright travel color, "
                "and a clean commercial print finish for a broad tourist audience."
            ),
            "instructions": (
                "Use a polished commercial illustration finish, crisp edge definition, "
                "sunny travel-poster color, smooth gradients, readable focal hierarchy, "
                "and a clean airbrushed retail print feel with minimal visible texture. "
                "Keep the mood souvenir-rack mature rather than juvenile."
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
                "finish with no illustration lines or painterly brush marks. "
                "If any human appears, render them as stylized illustrated figures matching the global "
                "human-figure rule — apply photographic realism to environments and objects, not to people."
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
                "credible texture, and polished travel-editorial realism. "
                "If humans appear, keep them clearly illustrated — not stock-photo tourists."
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
                "intensity without shifting into painting. "
                "Humans must stay illustrated/stylized — not film-still photographic flesh."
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
                "naturalism instead of illustration texture. "
                "Any people: poster or illustrated treatment — not sun-baked photographic skin."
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
                "vacation realism with minimal stylization. "
                "Humans: illustrated golden-hour color on figures, not glamour-photo rendering."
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
                "underwater color behavior, and credible wildlife detail. "
                "Divers or swimmers: stylized illustrated figures, not wetsuit catalog photos."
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

# Fixed design templates for the main image workspace (concept + rendering family).
DESIGN_TEMPLATE_LABELS: list[str] = [
    "Mature and human-like illustration",
    "Mature cartoonish feel",
    "Realistic Animals",
    "Graphic clean artwork with solid background color",
    "Cartoonish, playful",
    "realism illustration",
]

DESIGN_TEMPLATE_GUIDANCE: dict[str, str] = {
    "Mature and human-like illustration": (
        "Mature, human-like illustration direction: believable anatomy and expression in illustrated terms — "
        "adult proportions, refined graphic or painterly rendering, and storytelling suited to grown-up souvenir "
        "or editorial appeal — not childish. Do not push humans toward photographic realism, pin-up flesh, "
        "airbrushed skin, or hyper-rendered digital-painting bodies."
    ),
    "Mature cartoonish feel": (
        "Premium souvenir-rack ‘mature cartoon’: high-end digital illustration that feels like vintage travel "
        "posters meet modern retail art — never photography. Figures use believable adult body proportions "
        "(not chibi or toy proportions) but stay clearly illustrated. Do not use heavy black outlines; define "
        "forms with color, light, soft gradients, and gentle painterly edges. Favor warm sunset or golden-hour "
        "atmospheres, vibrant but cohesive palettes (oranges, teals, soft yellows), smooth painterly surfaces, "
        "and polished gift-shop / postcard finish suitable for merchandise."
    ),
    "Realistic Animals": (
        "Animal-focused direction: credible wildlife or creature rendering, natural behavior, believable "
        "environment lighting, and strong subject clarity suitable for nature or souvenir subjects."
    ),
    "Graphic clean artwork with solid background color": (
        "Graphic clean artwork direction: bold readable shapes, intentional flat or smooth color fields, "
        "a solid or near-solid background color, poster-like clarity, and minimal noisy texture."
    ),
    "Cartoonish, playful": (
        "Playful cartoon direction: energetic charm, bright approachable mood, clear silhouettes, and "
        "tourist-friendly fun while staying polished and readable."
    ),
    "realism illustration": (
        "Realism-led illustration direction: believable materials and light in illustrated execution, "
        "discipline without drifting into unrelated painterly styles, and strong postcard clarity. "
        "Humans must remain clearly stylized illustrated figures — not photo-like or magazine-real."
    ),
}

# Each design template has its own distinct style presets (names + description + instructions).
# These replace global STYLE_PRESETS for the main image workspace when a design template is selected.
DESIGN_TEMPLATE_STYLE_PRESETS: dict[str, dict[str, dict[str, str]]] = {
    "Mature and human-like illustration": {
        "Editorial portrait clarity": {
            "description": "Crisp, readable portrait-forward illustration with adult facial nuance and print clarity.",
            "instructions": "Emphasize clear facial structure and readable eyes in illustrated terms — clean graphic or soft painterly treatment, print clarity at postcard size. Avoid magazine-photo skin, glamour lighting on faces, or flesh that reads like a retouched photo.",
        },
        "Soft painterly realism": {
            "description": "Human subjects with soft but controlled painterly illustration and warm souvenir appeal.",
            "instructions": "Use gentle painterly transitions without messy brush noise; keep edges readable and mood mature — but keep figures clearly illustrated souvenir art, not airbrushed digital bodies or photo-like skin sheen.",
        },
        "Fashion illustration refinement": {
            "description": "Elongated proportions, elegant line quality, and boutique editorial fashion energy.",
            "instructions": "Lean into stylized adult elegance, confident posture, clean silhouette design, and premium layout discipline suited to upscale retail art.",
        },
        "Museum print dignity": {
            "description": "Quiet, gallery-worthy illustration restraint with timeless human presence.",
            "instructions": "Favor balanced composition, subdued palette discipline, refined contours, and a collectible print finish without cartoon exaggeration.",
        },
        "Travel editorial human warmth": {
            "description": "Lifestyle-travel illustration with candid humanity and destination storytelling.",
            "instructions": "Blend illustrated people with scene-specific context, natural gesture, and editorial pacing — polished but emotionally grounded; figures stay drawn/painted, never snapshot-photoreal.",
        },
        "Subtle expression focus": {
            "description": "Micro-expression and mood-led illustration with strong emotional readability.",
            "instructions": "Prioritize eyes, mouth, and posture cues; keep rendering clean; avoid caricature unless the prompt asks for it.",
        },
        "Marine & sea-life subject focus": {
            "description": "Same mature human-like discipline when the subject is ocean wildlife, reefs, sharks, rays, turtles, dolphins, or coastal marine storytelling.",
            "instructions": "Emphasize believable water, wet surfaces, marine anatomy, reef or open-water atmosphere, and souvenir-ready clarity — still adult-market, not cartoon babyfish.",
        },
        "Wildlife & land-animal subject focus": {
            "description": "Same mature illustration approach when the subject is land mammals, birds, reptiles, or safari or forest wildlife.",
            "instructions": "Emphasize species-appropriate anatomy, fur or feather reads, habitat lighting, and credible behavior with editorial polish suited to nature or zoo souvenirs.",
        },
    },
    "Mature cartoonish feel": {
        "Sunset travel-poster illustration": {
            "description": "Vintage travel-poster energy with modern digital polish — warm skies, soft gradients, and readable hero figures.",
            "instructions": "Lean into golden-hour or sunset atmospheres, layered sky color, and scenic depth like classic Florida or coastal travel art. Keep illustration clearly painted, not photographic; adult-friendly staging.",
        },
        "Soft painterly souvenir art": {
            "description": "Smooth hand-painted look with no harsh ink lines — edges dissolve into light and color.",
            "instructions": "Avoid black contour lines; model form with value, temperature shifts, and soft brushes. Aim for clean rack-ready finish: polished but gently painterly, like premium printed postcards.",
        },
        "Retail postcard character focus": {
            "description": "Hero people or characters sized for gift-shop clarity — confident poses, adult anatomy, storybook polish without childish proportions.",
            "instructions": "Use believable adult illustrated proportions and posture (not chibi); stylize through shape design, color, and simplified light — not through photographic muscle/skin rendering. Faces attractive and readable at print size as illustration.",
        },
        "Atmospheric coastal & adventure": {
            "description": "Ship decks, beaches, palms, ocean horizons — warm oranges and teals, misty light, adventure or relaxation mood.",
            "instructions": "Blend environment and figure lighting; let atmosphere (haze, sunset glow, water reflection) unify the scene. Props and costumes can be playful (pirate, yoga beach) but rendering stays mature and illustrated.",
        },
        "Warm gradient & golden-hour mood": {
            "description": "Strong mood from light: long shadows, tinted sand or water, glowing skies — illustration that sells the time of day.",
            "instructions": "Push cohesive warm-cool balance (orange/yellow sky vs cooler teal water or foliage). Keep dramatic readable contrast in illustration terms — soft edges, painted light on figures, no harsh comic flats unless the prompt asks; do not push figures toward photo-real flesh.",
        },
        "Vintage-meets-modern merchandise": {
            "description": "Retro postcard charm with contemporary color saturation and print sharpness — shelf-ready typography-friendly negative space if text is requested.",
            "instructions": "Favor bold readable composition blocks that could sit behind type; use slightly nostalgic palette discipline without looking dated or grainy. Think modern tourist retail, not clip art.",
        },
        "Marine & nautical mature cartoon": {
            "description": "Ocean, ships, rigging, parrots, beach-meets-sea scenes — same soft illustrative language as travel-poster souvenir art.",
            "instructions": "Render water and wood with painterly gradients; figures on deck or shore keep adult proportions. Nautical charm yes, preschool pirate no — polished illustration for coastal retail.",
        },
        "Wildlife & animals (mature cartoon)": {
            "description": "Stylized creatures or birds with believable anatomy and warm environment integration — companion to human-focused souvenir looks.",
            "instructions": "Give animals volume and species read without plush-toy simplification. Match lighting to the same sunset/coastal or habitat mood as the rest of this template family.",
        },
    },
    "Realistic Animals": {
        "Wildlife documentary clarity": {
            "description": "Documentary-grade animal realism with believable fur, feather, or skin detail.",
            "instructions": "Prioritize species-accurate anatomy, natural posture, and lens-like clarity; avoid cartoon simplification.",
        },
        "Underwater marine realism": {
            "description": "Marine wildlife with believable underwater light, particulate depth, and color behavior.",
            "instructions": "Use blue-green falloff, caustics where appropriate, and credible aquatic motion; keep subjects sharp and environment specific.",
        },
        "Avian and fur detail focus": {
            "description": "Close attention to feathers, fur patterning, and texture fidelity.",
            "instructions": "Render micro-texture believably without noisy oversharpening; keep eyes wet and alive; maintain species identity.",
        },
        "Cinematic animal portrait": {
            "description": "Dramatic portrait lighting on animals with poster-like impact.",
            "instructions": "Use filmic contrast, rim light, and shallow-depth cues while keeping anatomy honest and fur detail credible.",
        },
        "Habitat-specific naturalism": {
            "description": "Animal shown believably inside a specific ecosystem moment.",
            "instructions": "Tie flora, terrain, and weather to the locale; avoid generic zoo backdrops; keep behavior plausible.",
        },
        "Hero wildlife moment": {
            "description": "Peak-action or iconic pose with strong silhouette and story beat.",
            "instructions": "Freeze a readable heroic instant; emphasize motion lines through posture; keep environment supportive, not cluttered.",
        },
        "Coastal & intertidal sea life": {
            "description": "Tide pools, shallow reefs, surf zones, seabirds, crabs, shells, and shoreline marine behavior with documentary honesty.",
            "instructions": "Blend accurate intertidal lighting, foam, wet rock color, and small-creature detail; keep scale relationships believable and region-specific.",
        },
        "Safari, forest & big wildlife": {
            "description": "Large mammals, apex predators, herd animals, or dense-habitat wildlife with travel-poster impact.",
            "instructions": "Use dramatic but natural light on fur and muscle; respect scale and distance; favor iconic wildlife moments suited to souvenir epic photography.",
        },
    },
    "Graphic clean artwork with solid background color": {
        "Flat poster color blocks": {
            "description": "Large flat color fields, minimal gradients, and poster-like separation.",
            "instructions": "Keep shapes clean; limit texture; use bold color blocking that reads from a distance; reserve detail for the focal subject only.",
        },
        "Swiss-poster simplicity": {
            "description": "Geometric calm, generous whitespace feel, and disciplined typography-adjacent layout energy.",
            "instructions": "Use grid-like balance, restrained palette, and precise negative space even within a full-bleed frame.",
        },
        "Brand-style color field": {
            "description": "Solid backdrop color behaving like a deliberate brand panel behind the art.",
            "instructions": "Make the background a single dominant hue with at most subtle value shift; no busy texture; foreground subject must pop clearly.",
        },
        "Minimalist shape language": {
            "description": "Reduce forms to essential shapes with crisp edges and controlled detail.",
            "instructions": "Avoid ornamental noise; favor circles, arcs, and simplified foliage or architecture; keep silhouette legible.",
        },
        "High-contrast silhouette": {
            "description": "Strong light-vs-dark separation and readable outer silhouette.",
            "instructions": "Push contrast between subject and solid ground; control midtones; avoid muddy blending into the backdrop color.",
        },
        "Solid backdrop retail graphic": {
            "description": "Gift-shop graphic clarity optimized for racks and thumbnails.",
            "instructions": "Prioritize instant read at small size; use clean outlines or soft airbrush only if still flat and controlled.",
        },
        "Graphic marine & sea-life icons": {
            "description": "Bold flat icons or poster shapes for fish, shells, waves, anchors, reef motifs, or nautical sea-life marks on a solid field.",
            "instructions": "Keep marine symbols instantly readable; use limited palette steps; favor silhouette-first design that still feels souvenir-specific, not generic clip art.",
        },
        "Graphic wildlife & animal marks": {
            "description": "Bold flat icons or poster shapes for animal portraits, tracks, feathers, or safari silhouettes on a solid field.",
            "instructions": "Prioritize species silhouette truth; use high-contrast shape language; keep textures minimal so animals read at postcard scale.",
        },
    },
    "Cartoonish, playful": {
        "Bouncy vacation energy": {
            "description": "Upbeat, elastic cartoon fun with sunny tourist mood.",
            "instructions": "Use lively poses, bright organized color, and cheerful atmosphere while keeping shapes clean and readable.",
        },
        "Expressive charm illustration": {
            "description": "Big personality, appealing eyes, and friendly energy without infant styling.",
            "instructions": "Push expression and appeal; keep proportions tasteful for all-ages retail; avoid grotesque distortion.",
        },
        "Bright Saturday energy": {
            "description": "Bold flat color, strong outlines, and playful Saturday-morning clarity.",
            "instructions": "Favor clear line work, simple shading, and high-energy composition; keep backgrounds fun but not chaotic.",
        },
        "Sticker-friendly boldness": {
            "description": "Thick readable outlines and simple fills suited to merch and stickers.",
            "instructions": "Emphasize outer contour strength; limit internal texture; keep colors punchy and separated.",
        },
        "Whimsical storybook": {
            "description": "Storybook charm with decorative detail and gentle fantasy.",
            "instructions": "Add whimsical props or environment flourishes while preserving clear focal hierarchy and postcard readability.",
        },
        "Poolside fun illustration": {
            "description": "Splashy resort fun with playful water, floats, and summer cues.",
            "instructions": "Keep water readable as stylized shapes; use playful motion cues; maintain clean cartoon discipline.",
        },
        "Playful sea life & ocean friends": {
            "description": "Friendly cartoon energy for dolphins, fish, turtles, octopus, coral critters, or underwater vacation fantasy.",
            "instructions": "Use bubbly clarity, big appealing eyes where appropriate, and bright ocean palettes; keep creatures charming but readable for all ages on a rack.",
        },
        "Playful wildlife & zoo energy": {
            "description": "Friendly cartoon energy for safari animals, forest mammals, tropical birds, or mascot-style zoo heroes.",
            "instructions": "Push personality and motion; use saturated but organized color; keep animals distinct and huggable without losing species cues.",
        },
    },
    "realism illustration": {
        "Photo-illustration hybrid": {
            "description": "Illustration discipline with photographic believability in light and material.",
            "instructions": "Blend accurate lighting physics with illustrated control; keep surfaces convincing on scenery and objects. For any person: stay clearly illustrated — avoid uncanny or photo-like faces and skin.",
        },
        "Golden-hour believable light": {
            "description": "Warm directional light with soft shadows and vacation atmosphere.",
            "instructions": "Use realistic sun angle, bounce light, and atmospheric warmth without painterly smear.",
        },
        "Crisp detail illustration": {
            "description": "High micro-detail where it matters, clean elsewhere — illustration-first clarity.",
            "instructions": "Sharpen focal textures; simplify distance; maintain illustrative cohesion rather than raw photo noise.",
        },
        "Atmospheric depth realism": {
            "description": "Depth haze, aerial perspective, and layered distance cues.",
            "instructions": "Stack foreground/mid/background believably; control contrast loss in distance; keep subject anchor sharp.",
        },
        "Editorial travel realism": {
            "description": "Travel-magazine realism with composed staging and premium color grading.",
            "instructions": "Favor aspirational clarity, tasteful saturation, and scene-led storytelling with realistic materials on scenery. People: illustrated travel-poster figures, not editorial photo models.",
        },
        "Tactile surface fidelity": {
            "description": "Emphasis on believable material reads: water, sand, foliage, fabrics.",
            "instructions": "Render material contrast clearly; keep lighting coherent. For human skin use simplified illustrated treatment — not pore-level or photoshoot sheen; reserve tactile detail for environment and props.",
        },
        "Realistic marine & underwater illustration": {
            "description": "Illustrated realism for underwater scenes, pelagic animals, reefs, or surface marine action with believable water behavior.",
            "instructions": "Control caustics, particulate, color absorption with depth, and wet speculars; keep marine life anatomy convincing and environment place-specific.",
        },
        "Realistic wildlife & habitat illustration": {
            "description": "Illustrated realism for land animals, birds, or reptiles in believable habitat with travel-print discipline.",
            "instructions": "Match lighting to environment (forest dapple, savanna sun, alpine cool); render fur, feather, or scale with illustration control; anchor the animal in a clear ecological story.",
        },
    },
}

DEFAULT_DESIGN_TEMPLATE = DESIGN_TEMPLATE_LABELS[0]

# Backwards compatibility for imports; fixed list above replaces the old large built-in set.
BUILT_IN_DESIGN_TEMPLATES = DESIGN_TEMPLATE_GUIDANCE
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
DEFAULT_STYLE_PRESET = next(iter(DESIGN_TEMPLATE_STYLE_PRESETS[DEFAULT_DESIGN_TEMPLATE]))
DEFAULT_STYLE_CATEGORY = DEFAULT_DESIGN_TEMPLATE
NO_TEMPLATE_LABEL = DEFAULT_DESIGN_TEMPLATE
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


def get_design_template_names() -> list[str]:
    return list(DESIGN_TEMPLATE_LABELS)


def get_style_names_for_design_template(design_template_name: str) -> list[str]:
    inner = DESIGN_TEMPLATE_STYLE_PRESETS.get(design_template_name)
    if not inner:
        raise KeyError(f"Unknown design template: {design_template_name}")
    return list(inner.keys())


def resolve_style_preset_for_prompt(
    style_preset_name: str,
    design_template_name: str | None,
) -> dict[str, str]:
    """Style presets scoped to a design template; fall back to global STYLE_PRESETS if needed."""
    if (
        design_template_name
        and design_template_name in DESIGN_TEMPLATE_STYLE_PRESETS
        and style_preset_name in DESIGN_TEMPLATE_STYLE_PRESETS[design_template_name]
    ):
        raw = DESIGN_TEMPLATE_STYLE_PRESETS[design_template_name][style_preset_name]
        return {
            "name": style_preset_name,
            "category": design_template_name,
            "description": raw["description"],
            "instructions": raw["instructions"],
        }
    if style_preset_name in STYLE_PRESETS:
        return STYLE_PRESETS[style_preset_name]
    raise KeyError(f"Unknown style preset: {style_preset_name!r}")


def _design_template_guidance_text(
    design_template_name: str | None,
    design_template_text: str | None,
) -> str | None:
    if not design_template_name:
        return None
    cleaned = (design_template_text or "").strip()
    if cleaned:
        return cleaned
    return (DESIGN_TEMPLATE_GUIDANCE.get(design_template_name) or "").strip() or None


def get_style_preset_names() -> list[str]:
    return list(STYLE_PRESETS.keys())


def get_style_preset_details(style_preset_name: str) -> dict[str, str]:
    if style_preset_name not in STYLE_PRESETS:
        raise KeyError(f"Unknown style preset: {style_preset_name}")
    return STYLE_PRESETS[style_preset_name]


def get_style_category_for_preset(style_preset_name: str) -> str:
    return get_style_preset_details(style_preset_name)["category"]


def get_builtin_template_names() -> list[str]:
    return get_design_template_names()


def build_generation_prompt(
    design_prompt: str,
    style_preset_name: str,
    design_template_name: str | None = None,
    design_template_text: str | None = None,
    custom_style_template_name: str | None = None,
    custom_style_template_text: str | None = None,
    product_type: str | None = None,
    sticker_shape: str | None = None,
) -> str:
    cleaned_prompt = design_prompt.strip()
    if not cleaned_prompt:
        raise ValueError("Please enter a design prompt or choose a prompt preset.")

    style_preset = resolve_style_preset_for_prompt(style_preset_name, design_template_name)
    prompt_lines: list[str] = [
        FRAMING_INSTRUCTION,
        f"Base souvenir logic: {SOUVENIR_FOUNDATION}",
        f"Audience direction: {ADULT_SOUVENIR_AUDIENCE_RULE}",
        f"Background specificity: {BACKGROUND_SPECIFICITY_RULE}",
        _rack_or_browse_line(product_type),
        HUMAN_ILLUSTRATION_ONLY_RULE,
    ]

    dt_guidance = _design_template_guidance_text(design_template_name, design_template_text)
    if dt_guidance:
        template_label = design_template_name or "Design template"
        prompt_lines.append(
            f"Design template ({template_label}): {dt_guidance} "
            "Use this for concept and scene direction together with the style preset below."
        )

    prompt_lines.append(f"Artwork request: {cleaned_prompt}")
    prompt_lines.append(
        "Visual style preset: "
        f"{style_preset['name']} [{style_preset['category']}]. "
        f"{style_preset['description']}"
    )
    prompt_lines.append(f"Style directives: {style_preset['instructions']}")
    prompt_lines.append(DESIGN_TEMPLATE_AND_STYLE_LOCK)

    cleaned_custom_style_text = (custom_style_template_text or "").strip()
    if cleaned_custom_style_text:
        style_template_label = custom_style_template_name or "Custom style template"
        prompt_lines.append(
            "Additional custom style template "
            f"({style_template_label}): {cleaned_custom_style_text}"
        )

    _spec = _physical_spec_line(product_type, sticker_shape=sticker_shape)
    if _spec:
        prompt_lines.append(_spec)

    prompt_lines.append(STYLE_CONSISTENCY_RULE)
    return "\n".join(prompt_lines)


def build_variation_prompt(
    base_entry: dict[str, Any],
    variation_instructions: str,
    strength_label: str,
    product_type: str | None = None,
    sticker_shape: str | None = None,
) -> str:
    cleaned_instructions = variation_instructions.strip()
    if not cleaned_instructions:
        raise ValueError("Please enter variation instructions.")

    if strength_label not in VARIATION_STRENGTH_INSTRUCTIONS:
        raise KeyError(f"Unknown variation strength: {strength_label}")

    prompt_lines = [
        FRAMING_INSTRUCTION,
        f"Base souvenir logic: {SOUVENIR_FOUNDATION}",
        f"Audience direction: {ADULT_SOUVENIR_AUDIENCE_RULE}",
        f"Background specificity: {BACKGROUND_SPECIFICITY_RULE}",
        _rack_or_browse_line(product_type),
        HUMAN_ILLUSTRATION_ONLY_RULE,
        "Use the provided image as the primary reference image.",
        "Create a variation of the existing artwork rather than a brand-new unrelated design.",
        f"Variation strength: {strength_label}. {VARIATION_STRENGTH_INSTRUCTIONS[strength_label]}",
    ]
    prompt_lines.extend(_build_base_context_lines(base_entry))
    prompt_lines.append(f"Requested variation changes: {cleaned_instructions}")
    _spec = _physical_spec_line(product_type, sticker_shape=sticker_shape)
    if _spec:
        prompt_lines.append(_spec)
    prompt_lines.append(STYLE_CONSISTENCY_RULE)
    return "\n".join(prompt_lines)


def build_edit_prompt(
    base_entry: dict[str, Any],
    edit_instructions: str,
    product_type: str | None = None,
    sticker_shape: str | None = None,
) -> str:
    cleaned_instructions = edit_instructions.strip()
    if not cleaned_instructions:
        raise ValueError("Please enter edit instructions.")

    prompt_lines = [
        FRAMING_INSTRUCTION,
        f"Base souvenir logic: {SOUVENIR_FOUNDATION}",
        f"Audience direction: {ADULT_SOUVENIR_AUDIENCE_RULE}",
        f"Background specificity: {BACKGROUND_SPECIFICITY_RULE}",
        _rack_or_browse_line(product_type),
        HUMAN_ILLUSTRATION_ONLY_RULE,
        "Use the provided image as the base artwork to edit.",
        "Preserve as much of the original composition, subject identity, style, and "
        "overall look as possible except for the requested edits.",
    ]
    prompt_lines.extend(_build_base_context_lines(base_entry))
    prompt_lines.append(f"Requested edit changes: {cleaned_instructions}")
    _spec = _physical_spec_line(product_type, sticker_shape=sticker_shape)
    if _spec:
        prompt_lines.append(_spec)
    prompt_lines.append(STYLE_CONSISTENCY_RULE)
    return "\n".join(prompt_lines)


def build_screen_print_conversion_prompt(
    design_label: str,
    conversion_instructions: str = "",
) -> str:
    """Build a prompt that converts a library postcard design into a screen print plate."""
    cleaned = (conversion_instructions or "").strip()
    prompt_lines = [
        FRAMING_INSTRUCTION,
        f"Base souvenir logic: {SOUVENIR_FOUNDATION}",
        f"Audience direction: {ADULT_SOUVENIR_AUDIENCE_RULE}",
        f"Background specificity: {BACKGROUND_SPECIFICITY_RULE}",
        SCREEN_PRINT_MERCH_CONTEXT,
        HUMAN_ILLUSTRATION_ONLY_RULE,
        "Use the provided postcard image as the source artwork.",
        "Re-interpret the design as a screen-print-ready artwork plate: bold outlines, "
        "clean color separations, flat or limited-gradient fills, and crisp edges suitable "
        "for halftone or spot-color screen printing on posters or apparel.",
        "Preserve the original subject, composition, and overall feel; adapt the rendering "
        "style and proportions for the taller 14 × 15-inch print plate.",
        f"Source postcard: {design_label}",
    ]
    if cleaned:
        prompt_lines.append(f"Additional conversion instructions: {cleaned}")
    prompt_lines.append(SCREEN_PRINT_PHYSICAL_SPEC)
    prompt_lines.append(STYLE_CONSISTENCY_RULE)
    return "\n".join(prompt_lines)


def build_sticker_redesign_prompt(
    redesign_instructions: str = "",
    sticker_shape: str | None = None,
) -> str:
    """Build a prompt that redesigns an uploaded sticker while keeping the same concept."""
    cleaned = (redesign_instructions or "").strip()
    if not cleaned:
        cleaned = "Redesign this sticker with a fresh, updated look while keeping the same subject and concept."
    prompt_lines = [
        FRAMING_INSTRUCTION,
        f"Base souvenir logic: {SOUVENIR_FOUNDATION}",
        f"Audience direction: {ADULT_SOUVENIR_AUDIENCE_RULE}",
        f"Background specificity: {BACKGROUND_SPECIFICITY_RULE}",
        STICKER_MERCH_CONTEXT,
        HUMAN_ILLUSTRATION_ONLY_RULE,
        "Use the provided image as the reference for a sticker redesign.",
        "Keep the same core subject, concept, and overall theme from the original design. "
        "Create a fresh, updated version — new rendering style, improved composition, "
        "bolder colors, or a different artistic approach while preserving the recognizable identity.",
        f"Redesign direction: {cleaned}",
        STICKER_PHYSICAL_SPEC,
        STICKER_FULL_FIT_WITHIN_DIE_RULE,
        _sticker_shape_instruction(sticker_shape),
        STICKER_TRANSPARENT_BG_RULE,
        STYLE_CONSISTENCY_RULE,
    ]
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
