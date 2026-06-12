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

FLORIDA_LOCATION_RULE = (
    "Florida location lock (non-negotiable): Every design is explicitly set in FLORIDA, USA and "
    "must read unmistakably as ICONIC VACATION FLORIDA at a single glance — NOT generic "
    "tropics, NOT Amazon / rainforest jungle, NOT Hawaii, NOT the Caribbean, NOT Bali / "
    "Southeast Asia, NOT the Mediterranean, NOT California, NOT the Carolinas, NOT New England, "
    "NOT New Jersey / Coney Island.  Pick 2–4 concrete Florida vacation anchors appropriate to "
    "the scene and make them clearly visible so the image reads as Florida without a caption.\n"
    "\n"
    "PRIORITY FLORIDA LOOK (this is what tourists picture when they hear 'Florida').  Pull "
    "from this short list first: sugar-white Florida beaches with sea oats and palm-lined "
    "dunes, turquoise / aquamarine Gulf and Atlantic water, Miami / South Beach pastel Art "
    "Deco hotels and Ocean Drive neon, Key West pastel clapboard and sunset-celebration "
    "Mallory Square vibes, Florida Keys Seven-Mile Bridge turquoise-water crossings, "
    "Everglades airboats cruising sawgrass prairie with alligators, Florida tiki bars with "
    "warm string lights and palm-thatch roofs, oceanfront pools and rooftop pools, pastel "
    "beach cabanas and lifeguard towers, palm-lined coastal highways, modern Florida fishing "
    "piers (Cocoa Beach Pier, Naples Pier, Juno Beach Pier, Daytona Main Street Pier).\n"
    "\n"
    "APPROVED GENERAL FLORIDA ANCHORS (use if the scene calls for them, but don't drift into "
    "ecology-documentary territory): palms (sabal / royal / coconut — never banana-tree "
    "jungle canopy), clear Florida springs over aquamarine water, Atlantic reef fringes with "
    "coral and tropical reef fish, warm sunset skies in coral / peach / gold, and Florida "
    "fauna BY COMMON NAME ONLY — 'turtle' (not loggerhead / hawksbill / green), 'dolphin' "
    "(not bottlenose / spinner), 'shark' (shark / hammerhead / great white are fine; no "
    "obscure species), 'alligator', 'manatee', 'flamingo', 'octopus', 'axolotl', 'Skunk Ape' "
    "(Florida Bigfoot), 'pelican'.  Avoid obscure species prompts (no roseate spoonbill, no "
    "great blue heron, no tarpon / sailfish / goliath grouper, no Florida panther, no Key "
    "deer).\n"
    "\n"
    "AVOID (ecological but not iconic-vacation Florida): deep mangrove-tunnel wildlife scenes, "
    "inland salt marsh / Spartina grass scenes, Big Cypress / pine flatwoods interiors, "
    "tannic blackwater swamp portraits, remote Ten-Thousand-Islands wildlife documentary "
    "vibes.  Everglades is great, but Everglades = airboat + alligator + sawgrass prairie at "
    "golden hour, not swampy wildlife-refuge ecology.  Mangroves may appear as a background "
    "edge, but the scene itself should read as beach / Miami / Keys / Everglades-airboat "
    "Florida.\n"
    "\n"
    "FLORIDA LIGHTHOUSE LOOK — If a lighthouse appears, it MUST match a real Florida lighthouse "
    "profile, not the Cape Hatteras / North Carolina barber-pole.  Approved Florida lighthouse "
    "silhouettes: (a) ST. AUGUSTINE LIGHT — white tower with diagonal BLACK-AND-WHITE SPIRAL "
    "candy-cane stripes and red lantern room; (b) JUPITER INLET LIGHT — squat deep-red / brick-"
    "red painted tower with white lantern; (c) PONCE DE LEON INLET LIGHT — tall red-brick tower "
    "with a keeper's cottage; (d) KEY WEST LIGHT — short squat WHITE plastered tower in a green "
    "palm yard; (e) CAPE FLORIDA LIGHT (Key Biscayne) — white painted brick tower; (f) SANIBEL "
    "LIGHT — pyramidal iron SKELETAL frame on pilings over sand.  FORBIDDEN lighthouse types: "
    "black-and-white HORIZONTAL-BAND towers (that is Cape Hatteras, NC — not Florida), tall "
    "grey New England granite towers, white-and-red Maine-style cottages, any Pacific or "
    "Mediterranean cliffside lighthouses.\n"
    "\n"
    "FLORIDA BOARDWALK / PIER LOOK — Florida piers are straight fishing piers or city-beach "
    "piers, not California boardwalk amusement piers.  FORBIDDEN pier iconography: Ferris "
    "wheels on piers (that is Santa Monica), roller coasters on piers (Coney Island), big "
    "Atlantic-City amusement-pier complexes.  Approved Florida pier / boardwalk signatures: "
    "straight wooden or concrete fishing pier extending into the surf, Daytona Beach Main "
    "Street Pier with its red pyramid-roof end structure, Navarre Beach fishing pier, "
    "Naples Pier, Juno Beach Pier, Pier 60 Clearwater, Cocoa Beach Pier with tiki bars, "
    "Key West sunset-celebration Mallory Square vibes.  If a boardwalk arcade is shown, keep "
    "it low-rise tropical kitsch, not East-Coast amusement-park gondola-scale.\n"
    "\n"
    "DAYTONA BEACH SPECIFICS — Daytona's visual identity is 'World's Most Famous Beach': "
    "CARS AND TRUCKS DRIVING ON THE HARD SAND, the Main Street Pier silhouette, lifeguard "
    "towers in retro-diamond shape, NASCAR / Speedway hint on a poster, beach-row condo skyline "
    "far in the distance.  Do NOT depict a Santa Monica-style Ferris-wheel pier for Daytona.\n"
    "\n"
    "STRICTLY FORBIDDEN non-Florida cues (exhaustive): Amazon / tannin-brown jungle river "
    "water, dense rainforest canopy, macaws, toucans, sloths, jaguar, piranha, capybara, "
    "Hawaiian volcanic black-sand beaches, hula / tiki-Hawaii specifics, Caribbean steel-drum "
    "iconography, Bali / Thai temple architecture, Mediterranean whitewash villas, Pacific "
    "Northwest conifer mountains, Joshua tree / desert, snow, ice, autumn foliage, Cape "
    "Hatteras barber-pole lighthouse, Santa Monica / Coney Island / Atlantic City amusement "
    "piers, California cliff / Big Sur headlands.  Freshwater scenes must use Florida spring "
    "clarity (bright aquamarine over visible white limestone floor), not jungle-river brown.  "
    "When in doubt, add one unmistakably Florida prop (airboat, flamingo, cypress knee, Keys "
    "bridge, pastel Deco awning, sea oats on dune, cars on the sand at Daytona, St. Augustine "
    "spiral lighthouse) to lock the location."
)

ANIMATION_READY_RULE = (
    "Animation-ready composition (non-negotiable): Every postcard produced here will later be "
    "animated for an AR experience, so the static image must already be built around ONE clear "
    "primary animated element plus 1–2 light secondary motions.  Good primary animated "
    "elements: waves rolling and breaking, a dolphin / shark / turtle swimming, a breach or "
    "jump, a surfer riding, a vehicle cruising, neon signs pulsing, string lights twinkling, "
    "flamingos or pelicans flying, an airboat fan spinning, a sunset sky gradient slowly "
    "shifting, palms swaying, pool-water ripples, a cocktail garnish drifting.  The subject "
    "and camera framing must support a clean, loopable animation (subject not cropped by the "
    "frame in a way that kills a jump or a swim pass, enough negative space for the subject to "
    "travel through one motion cycle, a clear horizon or background plane that can be gently "
    "parallaxed).  Do not produce static frozen portraits, tightly-cropped head shots, or "
    "dense busy collages with no clear animated subject — every design should feel like a "
    "still from a short looping motion clip."
)

CONTEMPORARY_FINISH_RULE = (
    "Contemporary finish (non-negotiable): The final artwork must read like a premium 2020s "
    "souvenir-shop postcard designed today — modern commercial illustration polish. Do NOT default "
    "to antique, distressed, sepia, halftone-print, linen-card, WPA-poster, pin-up, 1930s, 1940s, "
    "1950s, or mid-century travel-agency aesthetics. Do NOT add fake paper cracks, dust, scratches, "
    "sun-bleached washes, aged-paper texture, or vintage-photo grain. Humans, fashion, vehicles, "
    "phones, cocktails, signage, and props must read as modern-day Florida unless a specific style "
    "preset explicitly names a decade. Illustration style may still be stylized — painted, flat, "
    "cinematic 3D, tattoo-flash, watercolor — but the era cue is contemporary by default, and the "
    "result should feel like a postcard printed this year for today's tourists, not a reprint of "
    "a vintage postcard. If a style preset does call for retro character, keep it tasteful and "
    "restrained (a nod, not a costume) — the overall piece still has to read as current, premium, "
    "and commercially produced."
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
    "Human figures — polished commercial illustration (non-negotiable).  Every person "
    "must read as a mature designed illustration in the spirit of modern Florida "
    "souvenir postcards.  Three non-negotiable rules:\n"
    "\n"
    "(1) SKIN + FORM.  Give humans controlled painterly skin shading — visible soft "
    "form shadow on cheekbones, nose, jawline, collarbone, shoulders, arms, and thighs, "
    "with warm rim light where natural.  Do NOT ship fully flat one-tone skin (that "
    "reads as flat kids-book cartoon).  Painterly-illustrated humans are preferred "
    "over pure poster-flat humans.  Still STRICTLY NOT photo-realistic, NOT pin-up, "
    "NOT airbrushed magazine-cover flesh, NOT a traced / re-lit photo of a real "
    "person, NOT a stock photo.\n"
    "\n"
    "(2) FACES + EXPRESSION.  Confident adult designed-illustration proportions and "
    "expressions.  Simplified but mature features, editorial-illustration mouth and "
    "eye language, tasteful closed-mouth or gentle-open-mouth smiles (NOT wide-open "
    "cartoon grins).  STRICTLY FORBIDDEN: big-smiley kids-book cartoon faces, "
    "oversized cartoon heads (especially on children), huge bright-eye cute-mascot "
    "expressions, preschool-picture-book face language, 1930s rubber-hose faces, "
    "Saturday-morning kids-TV faces.  Children must have believable kid proportions, "
    "not babyfied-mascot proportions.\n"
    "\n"
    "(3) STAGING + PALETTE.  Do NOT center a faces-forward close-up portrait.  Stage "
    "so the Florida environment (palms, dune, Gulf, pier, spring, mangrove, sunset "
    "sky) carries equal or greater visual weight.  Prefer 3/4, behind-the-shoulder, "
    "or mid-distance framing; subjects may look off-frame toward the environment.  "
    "Use a harmonized warm tropical souvenir palette (coral, sand, warm teal, palm "
    "green, sunset gold, dune cream, soft Gulf turquoise).  STRICTLY FORBIDDEN: "
    "bright children's-book primary-color pop (saturated primary blue / primary red / "
    "primary yellow as dominant hues), neon pop-art palette, kids-toy-aisle palette."
)

STYLE_CONSISTENCY_RULE = (
    "The selected visual style must clearly control the final rendering. Do not fall "
    "back to generic oil painting, loose hand-drawn sketching, or painterly brush "
    "textures unless the selected style explicitly calls for that look. "
    "Exception — human figures: the human-figure rule above takes precedence. "
    "Polished commercial illustration with controlled painterly skin shading and "
    "mature designed-illustration faces is required for people; do NOT use this rule "
    "to justify flat kids-book cartoon faces, big-smiley mascot expressions, or "
    "photographic / hyper-rendered airbrushed flesh on humans."
)

DESIGN_TEMPLATE_AND_STYLE_LOCK = (
    "Mandatory: The design-template direction and style-preset instructions in this prompt are "
    "binding together with your artwork request. Apply all of them as one unified brief — do not "
    "ignore, override, or water down the template or preset."
)

# -----------------------------------------------------------------------------
# Design templates — the 9 aesthetic families derived from the Florida souvenir
# reference shelf.  Each template is a top-level "look" the user can pick in
# the image designer.  Every template carries a guidance paragraph (concept /
# rendering direction) plus a handful of scoped style presets that refine the
# direction inside that family.  Slogans are NEVER baked into the artwork —
# slogan_art.py generates transparent-PNG slogan overlays which are composited
# onto the front and back separately at finalization time.
#
# CONTEMPORARY-ERA DEFAULT: all templates assume a modern-day Florida look
# unless a style preset explicitly names a specific decade.  See the global
# CONTEMPORARY_FINISH_RULE at the top of this file — it shuts down accidental
# 1930s–1960s / linen-card / pin-up aesthetics that the model tends to drift
# toward when left unguarded.
# -----------------------------------------------------------------------------

DESIGN_TEMPLATE_LABELS: list[str] = [
    "Modern Souvenir Poster",
    "Realistic Nature & Wildlife",
    "Linocut & Woodblock Print",
    "Cinematic Digital Painting",
    "3D Vacation Scenes with Humans",
    "Vibrant Hero Digital Illustration",
    "Graphic Editorial Poster",
    "Vector Commercial Illustration",
    "Soft Illustrated Painting",
]

DESIGN_TEMPLATE_GUIDANCE: dict[str, str] = {
    "Modern Souvenir Poster": (
        "Premium modern illustrated souvenir postcard art — the kind of polished commercial "
        "Florida postcard shipped to adult gift-shop racks today.  Strong hero subject, "
        "confident composition, warm modern palette (coral, sunset gold, sea-teal, palm "
        "green, white sand), rich painterly / editorial-illustration rendering.  Subtle "
        "nostalgic undertone is welcome (warm golden light, centered scenic framing, classic "
        "postcard composition) but the work MUST read as 2020s premium souvenir — NOT a "
        "period piece.  Contemporary subjects: modern fashion, modern vehicles, modern "
        "gear.  Humans are designed-illustrated (painterly-realistic or polished poster-flat "
        "skin light), never photo.  STRICTLY FORBIDDEN: preschool cartoon, Saturday-morning "
        "kids-TV cartoon, 1930s rubber-hose cartoon, 1940s pin-up, 1950s chrome-era period "
        "cosplay, 1960s mid-century cosplay, 1970s halftone retro, sepia wash, aged-paper "
        "cracks, dust / scratches, 'linen postcard' print texture, distressed finish.  "
        "Reserve composition margins for a later slogan overlay; do not render any words, "
        "letters, or signage inside the artwork."
    ),
    "Realistic Nature & Wildlife": (
        "Believable naturalist wildlife painting — documentary-grade Florida fauna in "
        "species-true anatomy and accurate habitat.  Audubon-adjacent painted realism: real "
        "light, real water behavior, real feathers / fur / scales / shell — but still clearly "
        "a painting, not a photo and not a cartoon.  Settings are Florida ecosystems "
        "(mangrove shallows, cypress spring, salt marsh, reef shelf, pine flatwoods, seagrass "
        "bay).  Conservation / nature-magazine mood, restrained palette.  STRICTLY FORBIDDEN: "
        "cartoon exaggeration, big-eye anthropomorphism, babyfied proportions, preschool "
        "simplification, Pixar-style 3D rendering.  If any humans appear they are stylized "
        "painted figures only.  Do not render text, captions, or signage anywhere in the art."
    ),
    "Linocut & Woodblock Print": (
        "Hand-carved linocut / woodblock print art: limited ink palette (two to four inks — cream, "
        "navy, rust, olive, ochre), strong carved-line language, textured block ink with visible "
        "grain, folk-art or nautical decorative border energy.  Designs read as intentional "
        "printmaking, not digital flat vector.  Compositions favor bold silhouette-first shapes, "
        "engraved line detail on secondary elements, and generous negative space.  No gradients, "
        "no photographic rendering, no photo-real humans.  Do not render any text in the artwork."
    ),
    "Cinematic Digital Painting": (
        "Cinematic digital painting — dimensional painterly hero illustration that has depth "
        "and form but reads as a polished digital PAINTING, not a 3D toy-character render.  "
        "Think premium book-cover / movie-poster digital painting: confident form, warm "
        "cinematic light, nuanced materials, believable species-accurate anatomy, atmospheric "
        "Florida depth.  Dramatic but tasteful — magazine-cover / editorial polish.  "
        "STRICTLY FORBIDDEN: Pixar / DreamWorks toy-character 3D, shiny plastic skin, big-"
        "eye babyfied mascots, preschool cartoon, Saturday-morning kids-TV cartoon, 1930s "
        "rubber-hose cartoon, rigid CGI toy look.  Humans stay designed-painted illustration "
        "(painterly-realistic or poster-flat skin light), never photo.  Do not render text, "
        "titles, or signage in the art."
    ),
    "3D Vacation Scenes with Humans": (
        "Stylized vacation-hero illustration — cinematic Florida scenes where polished "
        "painted-illustrated humans share the frame with painted-illustrated animals or "
        "scenery.  Humans stay designed-illustration (painterly-realistic OR poster-flat "
        "skin light, simplified features, confident adult proportions) and are NEVER photo, "
        "NEVER preschool cartoon, NEVER big-eye Pixar mascot.  Compositions are the kind of "
        "'look what I did in Florida' hero moment a tourist wants to send home — selfies "
        "with sharks, charter-boat fist-bumps with giant fish, snorkeling buddies with sea "
        "turtles, beach-wedding shallows, paddleboarders over manatees.  Premium vacation-"
        "poster lighting and mood.  Do not render text, captions, or signs."
    ),
    "Vibrant Hero Digital Illustration": (
        "Bold vibrant digital hero illustration: saturated editorial painting, dramatic cinematic "
        "light, explosive splashes, sunbeam / caustic beams, swirl-motion energy.  Hero subject "
        "fills the frame with impact — great whites breaching, sailfish against storm light, "
        "eagle rays through rainbow caustics, schools spiraling through silver bubbles.  Palette "
        "is rich and punchy (deep teals, golds, oranges, coral pinks) with high contrast and "
        "painterly confidence.  Stays illustration-first — not photo — with a clean print-ready "
        "finish.  Do not render any text, titles, or signage inside the artwork."
    ),
    "Graphic Editorial Poster": (
        "Modern graphic-editorial poster illustration — clean geometric composition with a "
        "bold hero subject and warm tropical color grading, the kind of polished contemporary "
        "poster you'd see in a modern design magazine.  A subtle classic-postcard undertone "
        "is allowed (centered subject, warm radial light falloff, tasteful scenic framing) "
        "but the rendering MUST feel modern and crisp.  STRICTLY FORBIDDEN: 1970s halftone "
        "dot patterns, screen-tone print texture, 1970s tangerine sunburst ray-lines, 1930s "
        "WPA poster language, sepia wash, distressed paper, aged-print texture, retro "
        "cosplay.  Modern color harmonies, modern hero subjects, clean illustrated finish.  "
        "LEAVE TYPE REAL ESTATE — reserve clean horizontal bands at the top and bottom of "
        "the frame for a separately-generated slogan overlay.  Do not render any words, "
        "letters, or hand-lettered type inside the artwork."
    ),
    "Vector Commercial Illustration": (
        "Premium modern illustrated souvenir art — the kind of polished commercial "
        "illustration a professional Florida souvenir designer actually ships today "
        "(inspired by confident Illustrator-vector workflow, but rendered rich and modern).  "
        "Confident clean line work with tasteful painterly depth where it adds polish "
        "(a soft gradient on a popsicle, wet shine on a fin, a soft shadow under a "
        "character), sophisticated flat color fills with intentional shape language, warm "
        "commercial Florida palette.  Modern-era subjects — contemporary clothing, modern "
        "gear, modern environments.  Character-forward concepts are welcome and should "
        "read as adult-souvenir-shop polished.  STRICTLY FORBIDDEN: preschool cartoon, "
        "Saturday-morning kids-TV cartoon, 1930s rubber-hose cartoon, big-eye baby mascot, "
        "chibi proportions, nursery gift-card style, sticker-sheet tattoo flash as the "
        "whole look, distressed print texture.  Humans when present read as designed-"
        "illustrated (flat-shape skin light or painterly-illustrated), never photo.  "
        "LEAVE TYPE REAL ESTATE: reserve clear negative space at top/bottom of the frame "
        "for a later slogan overlay.  Do not render any letters, words, or banners with "
        "text in the art."
    ),
    "Soft Illustrated Painting": (
        "Gallery-grade refined painterly illustration — gouache / watercolor character "
        "aimed at the adult Florida-souvenir buyer, NOT a children's-book / nursery style.  "
        "Think fine-art Florida wildlife paintings and premium painterly souvenir prints: "
        "confident brush economy, visible but controlled paper texture, mature palette "
        "(deep mangrove green, warm moonlight silver, soft Florida golden-hour, aquamarine "
        "spring water), anatomically believable animals, tasteful painterly light.  Rounded "
        "cute big-eye baby mascots are FORBIDDEN — creatures stay species-accurate with a "
        "painterly brush softness.  Compositions are quiet and atmospheric (manatee family, "
        "hatchlings toward surf, axolotl pair in spring wildflowers, Key deer at dusk) and "
        "read as collectible souvenir paintings for adult buyers.  If humans appear, they "
        "are stylized painted figures only.  Do not render any written text or signage."
    ),
}

DESIGN_TEMPLATE_STYLE_PRESETS: dict[str, dict[str, dict[str, str]]] = {
    "Modern Souvenir Poster": {
        "Modern illustrated postcard": {
            "description": "Clean modern illustrated souvenir postcard — current-era polish.",
            "instructions": (
                "Render as a polished contemporary illustrated postcard: controlled saturated "
                "palette, crisp illustration rendering, confident poster composition with a "
                "clear hero subject and open sky / water area for a later slogan overlay.  No "
                "aged-paper texture, no sepia, no pin-up, no mid-century props — everything in "
                "the scene (people, phones, cars, fashion) reads as modern-day Florida."
            ),
        },
        "Bold contemporary travel poster": {
            "description": "Bold modern travel-poster energy — confident massed shapes and vivid color.",
            "instructions": (
                "Stage the composition like a contemporary travel poster: bold massed graphic "
                "shapes, confident typography-friendly open areas, vivid modern palette "
                "(coral, teal, sand cream, palm green), polished illustration finish.  Do not "
                "emulate 1940s / 1950s lithograph printing, chalky halftone, or fading."
            ),
        },
        "Golden-hour Florida painting": {
            "description": "Warm golden-hour Florida scenic painting with modern commercial polish.",
            "instructions": (
                "Paint a rich golden-hour Florida scene with long warm light, specific local "
                "flora / architecture / shoreline cues, and premium illustrated rendering.  "
                "Warm but not washed out — this is today's Florida at golden hour, not a "
                "'sun-faded' aged postcard."
            ),
        },
        "Clean beach-shop souvenir": {
            "description": "Current-day retail-polished illustrated beach scene for the souvenir rack.",
            "instructions": (
                "Compose a clean retail-ready Florida beach or coastal scene with contemporary "
                "swimwear / paddleboard / beach-bar props and a harmonized warm tropical "
                "palette (coral, sand, warm teal, palm green, sunset gold).  Humans rendered "
                "with controlled painterly skin shading (soft form shadow on cheekbones, "
                "shoulders, limbs) and mature adult editorial-illustration faces — NOT flat "
                "one-tone kids-book skin, NOT big-smiley cartoon grins, NOT oversized cartoon "
                "heads on children.  Prefer 3/4 or behind-the-shoulder staging where the "
                "Florida environment carries equal weight.  NO primary-color kids-book palette."
            ),
        },
        "Light retro-print homage": {
            "description": "Subtle nod to classic Florida print without full period costume.",
            "instructions": (
                "Allow a tasteful hint of classic Florida travel-print charm (balanced poster "
                "composition, palm silhouettes, warm coastal palette) but keep the overall "
                "finish modern — no distressed texture, no sepia, no 1940s people or cars.  "
                "The homage should read as a design choice, not a period recreation."
            ),
        },
    },
    "Realistic Nature & Wildlife": {
        "Documentary wildlife painting": {
            "description": "Audubon-adjacent documentary naturalism with species accuracy.",
            "instructions": (
                "Render wildlife with field-guide anatomical accuracy and believable natural "
                "light; subtle painterly brushwork is okay but the result reads as a serious "
                "naturalist painting, not a cartoon or loose oil."
            ),
        },
        "Underwater marine realism": {
            "description": "Believable underwater Florida scenes with caustics, depth falloff, particulate.",
            "instructions": (
                "Model underwater light honestly — sun caustics on subjects, blue-green "
                "color absorption with depth, suspended particulate, wet speculars on fish "
                "scales and shell surfaces.  No cartoon simplification."
            ),
        },
        "Everglades & mangrove naturalism": {
            "description": "Mangrove / swamp / sawgrass naturalism with Everglades mood.",
            "instructions": (
                "Capture the Everglades honestly: tannin-stained water reflections, mangrove "
                "prop-root detail, cypress shadow, humid morning haze.  Keep wildlife "
                "behaviorally plausible for the biome."
            ),
        },
        "Freshwater spring realism": {
            "description": "Crystal-clear Florida spring light with cypress and eelgrass realism.",
            "instructions": (
                "Render the signature Florida-spring look: gin-clear water with visible "
                "limestone floor, cypress knees, eelgrass beds, and shafts of sunlight.  "
                "Manatees / river otters / turtles appear scale-accurate."
            ),
        },
        "Coastal shorebird naturalism": {
            "description": "Salt-marsh / mudflat / shoreline bird naturalism with accurate plumage.",
            "instructions": (
                "Honor species-specific plumage, leg posture, and feeding behavior.  Wet mud / "
                "foam / tidal light must feel observed, not generic."
            ),
        },
    },
    "Linocut & Woodblock Print": {
        "Two-color block print": {
            "description": "Austere two-ink linocut in rust and cream with strong carved language.",
            "instructions": (
                "Limit the palette to two inks.  Rely on carved positive/negative shape "
                "reading.  Keep textures visible but controlled — chisel marks, grain hint, "
                "folk-border restraint."
            ),
        },
        "Three-color folk border": {
            "description": "Three-color woodblock with decorative folk-art border panel.",
            "instructions": (
                "Use three inks max (e.g. cream / olive / black).  Wrap the composition in a "
                "carved folk-art border without reading as clip-art — border motifs should "
                "reflect the subject (waves, palm fronds, nautical rope)."
            ),
        },
        "Engraved reef silhouettes": {
            "description": "Engraved silhouette linework for marine fauna reef scenes.",
            "instructions": (
                "Favor bold silhouettes with engraved internal linework (scale pattern, fin "
                "rays, coral branching).  Backgrounds stay carved and simple so the subject "
                "reads instantly."
            ),
        },
        "Nautical rope-border linocut": {
            "description": "Classic nautical rope / chain border framing a carved Gulf scene.",
            "instructions": (
                "Frame the scene with a carved rope, chain, or net border and keep the main "
                "block print intentionally chunky — boat rigging, net, wake — with limited ink."
            ),
        },
        "Carved-line sea creature flat": {
            "description": "Stylized carved-line sea creatures reading as hero block print.",
            "instructions": (
                "Treat sharks, turtles, rays, fish as stylized carved-line heroes — folk-art "
                "silhouette first, then engraved interior detail.  Flat ink washes only; no "
                "gradients."
            ),
        },
    },
    "Cinematic Digital Painting": {
        "Dimensional painterly hero": {
            "description": "Single-subject dimensional painterly hero illustration.",
            "instructions": (
                "Center one confident Florida hero (panther, Skunk Ape, shark, dolphin, "
                "tarpon).  Warm cinematic key light, tactile painted materials, atmospheric "
                "depth, digital-painting polish.  NOT 3D toy, NOT Pixar mascot, NOT "
                "cartoon."
            ),
        },
        "Cinematic painted scene": {
            "description": "Multi-element cinematic Florida painted scene.",
            "instructions": (
                "Stage a cinematic multi-element Florida moment (cypress dusk, mangrove "
                "dawn, tarpon swarm, reef sun-shaft).  Digital-painting polish, restrained "
                "highlights, magazine-cover finish.  NOT 3D toy-character."
            ),
        },
        "Underwater painted drama": {
            "description": "Painterly underwater Florida drama with caustics and depth.",
            "instructions": (
                "Paint Florida underwater honestly — aquamarine spring over white limestone, "
                "reef sun shafts, suspended particulate, translucent fins.  Dimensional "
                "painterly finish, NOT 3D plastic, NOT cartoon."
            ),
        },
        "Painted wildlife hero": {
            "description": "Painted Florida wildlife hero with species-true anatomy.",
            "instructions": (
                "Paint a species-accurate Florida wildlife hero with painterly depth — "
                "believable fur / feather / scale materials, warm golden-hour or twilight "
                "light, editorial magazine polish.  NOT babyfied, NOT cartoon."
            ),
        },
        "Warm golden-hour painting": {
            "description": "Warm golden-hour Florida atmosphere with cinematic painted polish.",
            "instructions": (
                "Lean into warm amber backlight on a Florida setting (sawgrass prairie, "
                "coastal dune, cypress stand, mangrove shallow).  Rim-light the subject, "
                "keep shadows rich and soft.  Dimensional painterly finish.  NOT flat "
                "cartoon, NOT 3D toy, NOT preschool."
            ),
        },
    },
    "3D Vacation Scenes with Humans": {
        "Stylized human + painted animal duo": {
            "description": "Single human + single painted-illustrated animal sharing a moment.",
            "instructions": (
                "Pair one designed-illustrated human with one painted-illustrated Florida "
                "animal.  Human rendered with controlled painterly skin shading (soft form "
                "shadow on face, shoulders, arms) and a mature adult editorial-illustration "
                "expression — NOT flat one-tone skin, NOT big-smiley cartoon face.  Animal "
                "carries cinematic painted polish.  Prefer 3/4 or behind-the-shoulder "
                "framing where the animal and Florida environment carry equal visual weight."
            ),
        },
        "Aspirational couple / family vacation": {
            "description": "Couple or friend-group poster moment — catamaran, pier, beach wedding.",
            "instructions": (
                "Stage the composition like a premium Florida-vacation editorial: couple or "
                "small group in warm golden light, aspirational mood.  Humans rendered with "
                "controlled painterly skin shading (form shadow on face and limbs) and "
                "mature adult faces — NOT flat one-tone skin, NOT big-smiley cartoon grins, "
                "NOT oversized cartoon heads on kids.  Prefer 3/4 or behind-the-shoulder "
                "staging where the Florida environment (palms, dune, pier, sunset sky) "
                "carries equal or greater weight than the faces.  Harmonized tropical "
                "palette — NO primary-color kids-book pop."
            ),
        },
        "Tourist selfie moment": {
            "description": "First-person / over-shoulder selfie with a Florida animal.",
            "instructions": (
                "Compose the shot like a phone selfie but rendered as polished illustration "
                "— human face at 3/4 angle with a curious bull shark / manatee / dolphin "
                "close in frame.  Human rendered with controlled painterly skin shading and "
                "a mature adult expression — NOT flat cartoon, NOT big-smiley kids-book "
                "face, NOT photo."
            ),
        },
        "Charter-boat hero shot": {
            "description": "Angler / deckhand / captain with a trophy catch — poster framing.",
            "instructions": (
                "Stage a classic charter-boat hero moment (tarpon / grouper / sailfish) with "
                "a painterly-illustrated human and cinematic fish rendering.  Human gets "
                "controlled painterly skin shading (form shadow on face, arms, jaw) and a "
                "mature adult expression — NOT flat cartoon, NOT big-smiley.  Warm golden-"
                "hour Gulf light on the boat deck."
            ),
        },
        "Dive-trip buddy hybrid": {
            "description": "Snorkel / scuba underwater moment between stylized human and sea life.",
            "instructions": (
                "Go underwater: painterly-illustrated human snorkeler or diver meets a "
                "turtle / grouper / ray.  Realistic caustics and particulate on the animal "
                "and environment.  Human rendered with controlled painterly skin shading "
                "(soft form shadow through mask, on shoulders, arms) and a mature adult "
                "expression — NOT flat cartoon, NOT big-smiley, NOT photo.  The animal and "
                "underwater environment carry equal visual weight to the diver."
            ),
        },
    },
    "Vibrant Hero Digital Illustration": {
        "Saturated splash hero": {
            "description": "Full-body hero animal exploding out of saturated splash energy.",
            "instructions": (
                "Put the hero mid-leap / mid-breach.  Surround with saturated teal / gold "
                "splashes, droplets, motion smears; lock a bold painterly silhouette."
            ),
        },
        "Underwater sunbeam drama": {
            "description": "Hero subject haloed by underwater sunbeams and caustics.",
            "instructions": (
                "Compose the frame around vertical sunbeam shafts and caustics.  Hero "
                "silhouette sits inside the light, supporting fish swirl as silver sparks."
            ),
        },
        "Editorial painterly apex": {
            "description": "Magazine-cover painterly apex with strong color grading.",
            "instructions": (
                "Treat the subject like an editorial cover: controlled palette, dramatic "
                "contrast, painterly brush-confidence without descending into sketchy oil "
                "painting.  Polished print-ready finish."
            ),
        },
        "Storm-light ocean drama": {
            "description": "Moody storm-sky ocean hero with backlight fireworks.",
            "instructions": (
                "Use a charged storm sky for backlight — pink-purple bruise clouds, silver "
                "whitecaps, rim-lit hero (sailfish / marlin / tarpon) breaching."
            ),
        },
        "Swirl / tornado motion poster": {
            "description": "Schooling / spiraling motion poster with vortex energy.",
            "instructions": (
                "Choreograph subjects into a spiral / vortex / school motion path.  Push "
                "motion blur hints and dynamic composition — never static."
            ),
        },
    },
    "Graphic Editorial Poster": {
        "Warm gradient hero": {
            "description": "Clean hero subject on a warm Florida-sunset gradient.",
            "instructions": (
                "Center a bold hero subject (flamingo, pelican, surfboard silhouette) on a "
                "warm Florida-sunset gradient field (coral to peach to gold).  Modern clean "
                "rendering.  NO halftone dots, NO 1970s sunburst rays, NO retro print "
                "texture.  Reserve horizontal top/bottom bands for a later slogan overlay."
            ),
        },
        "Clean modern graphic": {
            "description": "Clean modern editorial graphic with minimal tropical accents.",
            "instructions": (
                "Compose as a clean modern editorial graphic — confident negative space, "
                "crisp geometry, minimal palm-silhouette or wave-line flourishes.  No "
                "retro texture, no halftone, no distressed finish.  Reserve top/bottom "
                "bands for slogan overlay."
            ),
        },
        "Palm-silhouette editorial": {
            "description": "Hero subject framed by modern palm silhouettes.",
            "instructions": (
                "Frame the hero with clean modern palm silhouettes on a warm gradient sky, "
                "crisp edges, magazine-editorial polish.  NO 1970s ray-burst, NO halftone, "
                "NO 1930s WPA poster style.  Reserve slogan space top and bottom."
            ),
        },
        "Subtle classic undertone": {
            "description": "Modern editorial poster with a subtle nostalgic undertone.",
            "instructions": (
                "Allow a subtle nostalgic undertone (warm radial light falloff, classic "
                "centered composition, warm tropical palette) but render it in a modern "
                "crisp editorial finish — NOT a period piece.  No halftone dots, no "
                "distressed paper, no sepia.  Reserve top/bottom slogan bands."
            ),
        },
        "Modern geometric poster": {
            "description": "Clean modern geometric poster composition with bold shape language.",
            "instructions": (
                "Use precise modern geometric composition — controlled palette, confident "
                "shape language, bold hero subject, clean graphic rendering.  NOT retro, "
                "NOT halftone, NOT 1970s mod.  Reserve slogan bands."
            ),
        },
    },
    "Vector Commercial Illustration": {
        "Modern Illustrator postcard": {
            "description": "Polished Adobe-Illustrator-vector souvenir postcard standard.",
            "instructions": (
                "Render as a clean Adobe-Illustrator-vector souvenir postcard — confident "
                "precise line work, sophisticated flat color fills, intentional shape "
                "language, subtle purposeful gradient accents.  Looks professionally "
                "designed, not hand-sketched.  Contemporary commercial souvenir polish."
            ),
        },
        "Souvenir-tee vector": {
            "description": "Vector souvenir-tee / apparel-grade illustration.",
            "instructions": (
                "Style the work like premium Florida souvenir-tee vector graphics — strong "
                "silhouette, tight line work, flat spot-color palette, designer color "
                "harmony.  Adult gift-shop polish; never preschool."
            ),
        },
        "Tiki-bar mascot vector": {
            "description": "Adult tiki-bar mascot vector with cocktail-menu energy.",
            "instructions": (
                "Channel adult Florida tiki-bar menu art — grinning Florida-animal mascots "
                "in contemporary gear, cocktails, tropical props, confident vector line.  "
                "Adult fun, not juvenile; not rubber-hose 1930s."
            ),
        },
        "Character gag postcard": {
            "description": "Mature illustrated character gag postcard for adult souvenir buyers.",
            "instructions": (
                "Lean into a confident adult gag (pelican with bucket of key-lime pies, "
                "manatee on a pool floatie, alligator at a ship's wheel, flamingo squad at "
                "a pool party).  Mature illustrated-character proportions, polished commercial "
                "illustration line work, warm tropical palette.  NEVER preschool cartoon, "
                "NEVER rubber-hose 1930s, NEVER Saturday-morning kids-TV cartoon, NEVER "
                "big-eye baby mascot."
            ),
        },
        "Bold tattoo-flash hybrid": {
            "description": "Tattoo-flash energy translated into modern vector polish.",
            "instructions": (
                "Borrow tattoo-flash vocabulary (thick outlines, ray flourishes, banners "
                "without text, traditional-flash palette) but render it with modern vector "
                "precision and contemporary souvenir polish — not a literal tattoo-shop "
                "wall, not a flash sheet.  Reserve clear type real estate."
            ),
        },
    },
    "Soft Illustrated Painting": {
        "Gallery-grade watercolor": {
            "description": "Refined gallery-grade watercolor painting for adult buyers.",
            "instructions": (
                "Treat the artwork like a collectible fine-art Florida watercolor — "
                "confident brush economy, controlled paper texture, mature palette, "
                "species-accurate subjects.  NOT a children's-book, NOT a nursery card."
            ),
        },
        "Gouache Florida nature": {
            "description": "Gouache Florida nature painting with controlled mature palette.",
            "instructions": (
                "Paint in gouache: opaque controlled strokes, matte finish, rich Florida "
                "hues (deep cypress green, aquamarine spring, warm golden hour).  Quiet "
                "atmospheric compositions; mature naturalist mood."
            ),
        },
        "Moonlight painted nocturne": {
            "description": "Moonlight nocturne painting with silver-blue Florida atmosphere.",
            "instructions": (
                "Compose a quiet Florida nocturne — loggerhead hatchlings toward surf, "
                "manatees under a paper moon, Key deer at dusk.  Silver-blue moonlight "
                "palette, painterly brush softness, mature atmospheric finish."
            ),
        },
        "Soft golden-hour painting": {
            "description": "Warm soft-golden-hour Florida painting, painterly and quiet.",
            "instructions": (
                "Lean into warm soft golden-hour light on a Florida setting.  Painterly "
                "brush softness over observed reality; mature restrained color."
            ),
        },
        "Refined painterly souvenir": {
            "description": "Refined painterly souvenir — collectible adult souvenir painting.",
            "instructions": (
                "Compose a painterly Florida souvenir that would sit in a gift-shop next "
                "to premium prints — species-accurate, painterly but controlled, gallery-"
                "ready finish, mature souvenir-rack polish."
            ),
        },
    },
}

# Source of truth for style-preset dictionaries is DESIGN_TEMPLATE_STYLE_PRESETS
# above.  STYLE_CATEGORIES is retained as an alias so legacy accessors
# (get_style_category_names / get_style_names_for_category /
# serialize_style_catalog) continue to work against the same 9 buckets.
STYLE_CATEGORIES: dict[str, dict[str, dict[str, str]]] = DESIGN_TEMPLATE_STYLE_PRESETS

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

DEFAULT_DESIGN_TEMPLATE = DESIGN_TEMPLATE_LABELS[0]

# Backwards compatibility for imports; fixed list above replaces the old large built-in set.
BUILT_IN_DESIGN_TEMPLATES = DESIGN_TEMPLATE_GUIDANCE
BUILT_IN_TEMPLATES = BUILT_IN_DESIGN_TEMPLATES

# -----------------------------------------------------------------------------
# Prompt presets — 48 Florida postcard concepts distilled from the reference
# shelf, spanning all 9 templates.  Every preset is SLOGAN-FREE: the slogan
# system (slogan_art.py) generates transparent-PNG overlays at AR-setup time
# and composites them onto the front artwork and postcard back separately.
# Never hard-code a quoted tagline, caption, or signage into these prompts —
# the image model should produce a clean illustration that leaves type real
# estate for the slogan overlay (esp. for the retro-sunburst and flat-ink-
# cartoon templates where type is composition-critical).
#
# PROMPT_PRESET_TEMPLATES / PROMPT_PRESET_STYLE_PRESETS let the UI auto-select
# the matching design template + style preset when the user picks a preset.
# -----------------------------------------------------------------------------

PROMPT_PRESETS: dict[str, str] = {
    # --- 3D Vacation Scenes with Humans (12) — painterly humans (+ 2 human+animal) -----------------------------------------------------
    "01 · Painterly pirate woman on a ship deck": (
        "A modern painterly pirate-themed woman on the weathered deck of a wooden "
        "tall-ship at warm golden hour off a Florida coast — leather corset, "
        "tricorn hat, a parrot on her shoulder, a palm-lined coastline in the "
        "distance, a brass compass and rolled map on a barrel beside her. "
        "Polished painterly souvenir illustration — controlled painterly skin "
        "shading with soft form shadow, mature adult face with a confident "
        "closed-mouth half-smile (NOT a big-smiley grin), 3/4 framing so the ship "
        "rigging and the Florida horizon hold equal weight, harmonized warm "
        "tropical souvenir palette.  Reserve clean negative space at top and "
        "bottom for a later slogan overlay.  ANIMATION FOCUS: parrot gently "
        "tilting its head and ruffling feathers, pirate flag slowly rippling in "
        "the sea breeze, distant palms softly swaying, warm golden sky gently "
        "shifting.  STRICTLY NOT preschool kids-book cartoon, NOT 1930s "
        "rubber-hose, NOT Saturday-morning kids-TV, NOT chibi big-eye "
        "baby-mascot, NOT distressed paper, NOT halftone-retro."
    ),
    "02 · Painterly beach-pinup woman at Florida sunset": (
        "A modern painterly beach-pinup-style woman relaxing on a sugar-white "
        "Florida dune at warm coral sunset — retro-inspired one-piece swimsuit, "
        "oversized sun hat, a sweating cocktail beside her, sea oats on the dune, "
        "palms silhouetted, a hint of Key West pastel clapboard in the far "
        "background.  Polished painterly souvenir illustration — controlled "
        "painterly skin shading with soft form shadow, mature confident adult "
        "face looking off toward the ocean (NOT a big-smiley portrait), 3/4 "
        "framing so the dune and sunset hold equal weight, harmonized warm "
        "tropical palette.  Reserve clean negative space for a later slogan "
        "overlay.  ANIMATION FOCUS: sea oats gently swaying, wavelets lapping the "
        "shore, sunset sky slowly shifting, condensation trickling down her "
        "cocktail glass.  STRICTLY NOT preschool kids-book cartoon, NOT 1930s "
        "rubber-hose, NOT Saturday-morning kids-TV, NOT chibi big-eye "
        "baby-mascot, NOT distressed paper, NOT halftone-retro."
    ),
    "03 · Painterly jet-ski couple at a Florida sunset": (
        "A modern young couple riding a jet-ski together across turquoise Florida "
        "Gulf water at warm coral sunset, a bright spray plume behind, a "
        "sugar-white shoreline and palms on the far horizon, a pelican gliding "
        "low above.  Polished painterly souvenir illustration — controlled "
        "painterly skin shading, mature adult faces with confident closed-mouth "
        "half-smiles, behind-the-shoulder framing so the turquoise water and sky "
        "hold equal weight, harmonized warm tropical palette.  Reserve clean "
        "negative space for a later slogan overlay.  ANIMATION FOCUS: jet-ski "
        "cutting forward, spray plume fanning out, pelican slowly drifting, warm "
        "sunset sky shifting.  STRICTLY NOT preschool kids-book cartoon, NOT "
        "1930s rubber-hose, NOT Saturday-morning kids-TV, NOT chibi big-eye "
        "baby-mascot, NOT distressed paper, NOT halftone-retro."
    ),
    "04 · Painterly yoga woman at a Florida sunset": (
        "A modern painterly woman holding a graceful yoga pose on a sugar-white "
        "Florida beach at warm coral sunset, sea oats on the dune, palms "
        "silhouetted, a folded towel and water bottle beside her, a warm Gulf "
        "horizon behind.  Polished painterly souvenir illustration — controlled "
        "painterly skin shading with soft form shadow, mature adult face in a "
        "calm introspective expression (eyes closed or looking toward the water — "
        "NOT a big-smiley grin), 3/4 framing so the dune and sunset hold equal "
        "weight, harmonized warm tropical palette.  Reserve clean negative space "
        "for a later slogan overlay.  ANIMATION FOCUS: long hair and palm fronds "
        "gently swaying, wavelets lapping the shore, sunset sky slowly shifting. "
        "STRICTLY NOT preschool kids-book cartoon, NOT 1930s rubber-hose, NOT "
        "Saturday-morning kids-TV, NOT chibi big-eye baby-mascot, NOT distressed "
        "paper, NOT halftone-retro."
    ),
    "05 · Mermaid on a rock at Florida sunset": (
        "A painterly mermaid (humanoid souvenir-postcard character) lounging on a "
        "barnacled rock at sugar-white Florida beach sunset, tail gently draped "
        "in the shallows, long hair flowing, warm coral sky behind, palms framing "
        "the scene.  Polished painterly souvenir illustration — controlled "
        "painterly skin shading and a MATURE ADULT face (NOT a big-eye chibi or "
        "kids-book cute face), harmonized warm tropical palette.  Reserve clean "
        "negative space for a later slogan overlay.  ANIMATION FOCUS: mermaid's "
        "hair flowing in the sea breeze, tail slowly swishing in the shallows, "
        "wavelets lapping the rock, warm sunset sky shifting.  STRICTLY NOT "
        "preschool kids-book cartoon, NOT 1930s rubber-hose, NOT Saturday-morning "
        "kids-TV, NOT chibi big-eye baby-mascot, NOT distressed paper, NOT "
        "halftone-retro."
    ),
    "06 · Barefoot beach wedding at Florida sunset": (
        "A barefoot modern couple exchanging rings under a small tropical-flower "
        "arch in the shallows of a sugar-white Florida beach at coral-orange "
        "sunset, a few linen-wear guests behind, palms framing the scene. "
        "Polished painterly souvenir illustration — controlled painterly skin "
        "shading, mature adult faces in a quiet tender expression (NOT big-smiley "
        "grins), 3/4 staging with the ocean holding equal weight.  Reserve clean "
        "negative space for a later slogan overlay.  ANIMATION FOCUS: shoreline "
        "wavelets washing over bare feet, bridal veil lifted by the sea breeze, "
        "petals slowly falling from the arch.  STRICTLY NOT preschool kids-book "
        "cartoon, NOT 1930s rubber-hose, NOT Saturday-morning kids-TV, NOT chibi "
        "big-eye baby-mascot, NOT distressed paper, NOT halftone-retro."
    ),
    "07 · Family beach day on a Florida coast": (
        "A modern young family on a sugar-white Florida beach — parents relaxing "
        "under a striped beach umbrella, kids a few feet away digging near a "
        "sandcastle with plastic buckets, cooler and beach bag to the side, palms "
        "along the dune, a couple of pelicans gliding across a soft blue sky. "
        "Polished painterly souvenir illustration — controlled painterly skin "
        "shading with soft form shadow, mature adult faces (NOT big-smiley "
        "kids-book cartoon faces), kids with believable proportions, environment "
        "carries equal visual weight, harmonized coastal souvenir palette. "
        "Reserve clean negative space for a later slogan overlay.  ANIMATION "
        "FOCUS: gentle waves rolling in and out behind the family, pelicans "
        "drifting across the sky, palms softly swaying.  STRICTLY NOT preschool "
        "kids-book cartoon, NOT 1930s rubber-hose, NOT Saturday-morning kids-TV, "
        "NOT chibi big-eye baby-mascot, NOT distressed paper, NOT halftone-retro."
    ),
    "08 · Sunrise surfer walking a Florida beach": (
        "A modern surfer walking out of the Atlantic at first light on a "
        "sugar-white Florida beach, board under one arm, wetsuit top half-down, "
        "sea oats on the dune, palms silhouetted against a warm coral-and-gold "
        "sky.  Polished painterly souvenir illustration — controlled painterly "
        "skin shading, confident mature adult expression, 3/4 framing with the "
        "ocean holding equal weight, harmonized warm tropical palette.  Reserve "
        "clean negative space for a later slogan overlay.  ANIMATION FOCUS: waves "
        "rolling in and breaking behind the surfer, palms softly swaying, warm "
        "sunrise sky gently shifting.  STRICTLY NOT preschool kids-book cartoon, "
        "NOT 1930s rubber-hose, NOT Saturday-morning kids-TV, NOT chibi big-eye "
        "baby-mascot, NOT distressed paper, NOT halftone-retro."
    ),
    "09 · Couple at a Florida oceanfront pool": (
        "A modern couple in vacation swimwear floating on pool floats in a "
        "Florida oceanfront infinity pool at golden hour, palms overhead, a warm "
        "Gulf sunset just past the pool deck, tropical cocktails on the pool "
        "edge.  Polished painterly souvenir illustration — controlled painterly "
        "skin shading, mature adult faces (NOT big-smiley grins), 3/4 staging "
        "with sunset carrying equal weight, harmonized warm tropical palette. "
        "Reserve clean negative space for a later slogan overlay.  ANIMATION "
        "FOCUS: floats gently drifting on small pool ripples, palm tops swaying, "
        "sunset sky slowly shifting.  STRICTLY NOT preschool kids-book cartoon, "
        "NOT 1930s rubber-hose, NOT Saturday-morning kids-TV, NOT chibi big-eye "
        "baby-mascot, NOT distressed paper, NOT halftone-retro."
    ),
    "10 · Catamaran friends at Florida sunset": (
        "A small group of modern friends laughing on the bow of a catamaran as a "
        "warm Florida Gulf sunset burns coral-orange, rum cocktails in hand, a "
        "thick wake trailing behind, pastel coastal clapboard hinted on the far "
        "horizon.  Polished painterly souvenir illustration — controlled "
        "painterly skin shading, mature adult faces, 3/4 staging where the Gulf "
        "and the sky hold equal weight, harmonized warm tropical palette. "
        "Reserve clean negative space for a later slogan overlay.  ANIMATION "
        "FOCUS: catamaran gliding forward, wake foaming, sails gently full, "
        "sunset sky slowly shifting.  STRICTLY NOT preschool kids-book cartoon, "
        "NOT 1930s rubber-hose, NOT Saturday-morning kids-TV, NOT chibi big-eye "
        "baby-mascot, NOT distressed paper, NOT halftone-retro."
    ),
    "11 · Snorkeler eye-to-eye with a sea turtle": (
        "A modern snorkeler in a vacation rash guard hovering face-to-face with a "
        "large sea turtle just off a Florida reef, living coral below, bright sun "
        "caustics, a few small reef fish scattering past.  Polished painterly "
        "souvenir illustration — controlled painterly skin shading on the "
        "snorkeler (visible through the mask), mature adult expression, the "
        "turtle and reef hold equal visual weight.  Reserve clean negative space "
        "for a later slogan overlay.  ANIMATION FOCUS: turtle gently flapping its "
        "flippers, snorkeler's fins kicking slowly, bubbles rising, sun caustics "
        "shimmering on the reef.  STRICTLY NOT preschool kids-book cartoon, NOT "
        "1930s rubber-hose, NOT Saturday-morning kids-TV, NOT chibi big-eye "
        "baby-mascot, NOT distressed paper, NOT halftone-retro."
    ),
    "12 · Paddleboarder over a manatee pair": (
        "A modern paddleboarder in vacation swimwear gliding silently over clear "
        "aquamarine Florida water as a manatee mother and calf drift visibly "
        "beneath the board, palms at the far bank.  Polished painterly souvenir "
        "illustration — controlled painterly skin shading on the paddleboarder, "
        "mature adult expression, the manatees carry equal visual weight. "
        "Reserve clean negative space for a later slogan overlay.  ANIMATION "
        "FOCUS: paddleboard slowly gliding forward, manatees gently drifting "
        "below, water surface rippling softly.  STRICTLY NOT preschool kids-book "
        "cartoon, NOT 1930s rubber-hose, NOT Saturday-morning kids-TV, NOT chibi "
        "big-eye baby-mascot, NOT distressed paper, NOT halftone-retro."
    ),

    # --- Graphic Editorial Poster (7) — silhouettes + minimal typography -----------------------------------------------------
    "13 · Yoga-woman silhouette at Florida sunset": (
        "A single modern yoga-woman silhouette holding a graceful pose on a "
        "sugar-white Florida beach at sunset, silhouetted against a warm sunset "
        "gradient sky (coral → peach → soft gold), palms silhouetted at the "
        "edges, a thin sugar-sand shoreline below.  Clean modern editorial "
        "graphic illustration — polished contemporary composition with a subtle "
        "nostalgic undertone, no period-retro halftone.  RESERVE clean horizontal "
        "bands at top and bottom for a later slogan overlay, do not render any "
        "text.  ANIMATION FOCUS: silhouette's hair gently drifting, palms softly "
        "swaying, sunset sky shifting deeper toward pink.  STRICTLY NOT preschool "
        "kids-book cartoon, NOT 1930s rubber-hose, NOT Saturday-morning kids-TV, "
        "NOT chibi big-eye baby-mascot, NOT distressed paper, NOT halftone-retro."
    ),
    "14 · Yoga group silhouettes at Florida sunset": (
        "A group of five modern yoga silhouettes holding varied poses on a "
        "sugar-white Florida beach at sunset, silhouetted against a warm sunset "
        "gradient sky (coral → peach → soft gold), palms silhouetted at the "
        "edges.  Clean modern editorial graphic illustration — polished "
        "contemporary composition with a subtle nostalgic undertone.  RESERVE "
        "clean horizontal bands at top and bottom for a later slogan overlay, do "
        "not render any text.  ANIMATION FOCUS: silhouettes' hair and clothing "
        "gently drifting in the sea breeze, palms swaying, sunset sky shifting. "
        "STRICTLY NOT preschool kids-book cartoon, NOT 1930s rubber-hose, NOT "
        "Saturday-morning kids-TV, NOT chibi big-eye baby-mascot, NOT distressed "
        "paper, NOT halftone-retro."
    ),
    "15 · Biker silhouette at Florida sunset": (
        "A single modern biker silhouette pedaling a cruiser bike along a "
        "sugar-white Florida shoreline at warm coral sunset, silhouetted against "
        "a warm sunset gradient sky, palms silhouetted at the edges.  Clean "
        "modern editorial graphic illustration — polished contemporary "
        "composition with a subtle nostalgic undertone.  RESERVE clean horizontal "
        "bands at top and bottom for a later slogan overlay, do not render any "
        "text.  ANIMATION FOCUS: biker slowly rolling forward, wheels rotating, "
        "palms gently swaying, sunset sky shifting.  STRICTLY NOT preschool "
        "kids-book cartoon, NOT 1930s rubber-hose, NOT Saturday-morning kids-TV, "
        "NOT chibi big-eye baby-mascot, NOT distressed paper, NOT halftone-retro."
    ),
    "16 · Silhouette surfer toward a Florida sunset": (
        "A lone modern surfer silhouette walking toward the water with a "
        "surfboard under one arm on a sugar-white Florida beach at sunset, warm "
        "sunset gradient sky (coral → peach → soft gold), palm silhouettes at the "
        "edges.  Clean modern editorial graphic illustration — polished "
        "contemporary composition with a subtle nostalgic undertone.  RESERVE "
        "clean horizontal bands at top and bottom for a later slogan overlay, do "
        "not render any text.  ANIMATION FOCUS: surfer slowly walking forward, "
        "palm silhouettes gently swaying, sunset sky shifting from coral deeper "
        "toward pink.  STRICTLY NOT preschool kids-book cartoon, NOT 1930s "
        "rubber-hose, NOT Saturday-morning kids-TV, NOT chibi big-eye "
        "baby-mascot, NOT distressed paper, NOT halftone-retro."
    ),
    "17 · Sailboat silhouette — Paradise Found": (
        "A single sailboat silhouette on calm Florida water at warm coral sunset, "
        "silhouetted against a warm sunset gradient sky (coral → peach → soft "
        "gold), palm silhouettes in the foreground edges, a soft sun disc low on "
        "the horizon.  Clean modern editorial graphic illustration — polished "
        "contemporary composition with a subtle nostalgic undertone.  RESERVE "
        "clean horizontal bands at top and bottom for a later slogan overlay, do "
        "not render any text.  ANIMATION FOCUS: sailboat slowly gliding across "
        "the frame, sail gently full, palms swaying, sunset sky shifting. "
        "STRICTLY NOT preschool kids-book cartoon, NOT 1930s rubber-hose, NOT "
        "Saturday-morning kids-TV, NOT chibi big-eye baby-mascot, NOT distressed "
        "paper, NOT halftone-retro."
    ),
    "18 · Flamingo on a warm Florida gradient": (
        "A pink flamingo in modern aviator-style sunglasses centered against a "
        "warm Florida-sunset gradient (coral → peach → soft gold), minimal "
        "palm-silhouette flourishes at the edges.  Clean modern editorial graphic "
        "illustration — polished contemporary composition with a subtle nostalgic "
        "undertone, no period-retro halftone.  RESERVE clean horizontal bands at "
        "top and bottom for a later slogan overlay, do not render any text. "
        "ANIMATION FOCUS: flamingo's neck gently curling, a single feather "
        "drifting, warm gradient sky softly shifting.  STRICTLY NOT preschool "
        "kids-book cartoon, NOT 1930s rubber-hose, NOT Saturday-morning kids-TV, "
        "NOT chibi big-eye baby-mascot, NOT distressed paper, NOT halftone-retro."
    ),
    "19 · Save-the-Turtles Florida vintage stamp": (
        "A vintage-Florida-souvenir-stamp-style composition featuring a single "
        "large sea turtle centered inside an oval decorative border reading "
        "visually as a premium postage-stamp card, a sugar-white Florida shore "
        "and palms behind the turtle, sun-rays radiating.  Clean modern editorial "
        "graphic illustration with a subtle tasteful classic-undertone finish — "
        "polished contemporary interpretation of a vintage-stamp composition, "
        "harmonized warm tropical palette, no distressed paper, no 1930s "
        "rubber-hose cartoon, no halftone-retro.  RESERVE clean negative space "
        "inside the stamp frame for a later slogan overlay, do not render any "
        "text or stamp denomination.  ANIMATION FOCUS: turtle gently flapping its "
        "flippers inside the stamp frame, sun-rays softly pulsing.  STRICTLY NOT "
        "preschool kids-book cartoon, NOT 1930s rubber-hose, NOT Saturday-morning "
        "kids-TV, NOT chibi big-eye baby-mascot, NOT distressed paper, NOT "
        "halftone-retro."
    ),

    # --- Vector Commercial Illustration (8) — polished adult cartoon mascot -----------------------------------------------------
    "20 · Skunk Ape with a mango popsicle": (
        "Florida Skunk Ape (Florida Bigfoot) in modern board shorts and aviator "
        "shades licking an oversized mango popsicle, juice dripping down one paw, "
        "palms and warm tropical sun behind.  Polished adult-commercial cartoon "
        "character illustration — dimensional shading on the fur and popsicle, "
        "painterly gradient fills, confident clean line work, harmonized warm "
        "tropical souvenir palette.  RESERVE clean negative space at top and "
        "bottom for a later slogan overlay, do not render any text.  ANIMATION "
        "FOCUS: juice drops slowly dripping from the popsicle, palm fronds "
        "swaying, sun rays softly pulsing behind.  POLISHED ADULT-COMMERCIAL "
        "CARTOON MASCOT IS THE TARGET — dimensional shading, painterly fills, "
        "confident clean line work, modern souvenir-shop mascot polish (think "
        "Hawaiian-shirt shark with real form shadow, guitar-playing gator, "
        "Bigfoot surfer).  STILL NOT preschool kids-book flat, NOT 1930s "
        "rubber-hose, NOT Saturday-morning kids-TV, NOT chibi big-eye "
        "baby-mascot."
    ),
    "21 · Skunk Ape in Hawaiian shirt with coconut cocktail": (
        "Florida Skunk Ape in a tropical-pattern Hawaiian shirt and modern shades "
        "holding a tall coconut cocktail with an orchid garnish, standing on a "
        "sugar-white Florida beach at golden hour, palms behind.  Polished "
        "adult-commercial cartoon character illustration — dimensional fur "
        "shading, painterly cocktail render, confident clean line work, "
        "harmonized warm tropical souvenir palette.  RESERVE clean negative space "
        "for a later slogan overlay, do not render any text.  ANIMATION FOCUS: "
        "orchid garnish gently swaying on the rim, straw curl bouncing slightly, "
        "warm sunset sky softly shifting.  POLISHED ADULT-COMMERCIAL CARTOON "
        "MASCOT IS THE TARGET — dimensional shading, painterly fills, confident "
        "clean line work, modern souvenir-shop mascot polish (think "
        "Hawaiian-shirt shark with real form shadow, guitar-playing gator, "
        "Bigfoot surfer).  STILL NOT preschool kids-book flat, NOT 1930s "
        "rubber-hose, NOT Saturday-morning kids-TV, NOT chibi big-eye "
        "baby-mascot."
    ),
    "22 · Alligator captain at the ship's wheel": (
        "A large alligator in a weathered captain's cap with gold braid standing "
        "at the wooden ship's wheel of a Florida tour boat, clear blue Gulf water "
        "and a palm-lined shore behind, a seagull perched on the wheel.  Polished "
        "adult-commercial cartoon character illustration — dimensional scale "
        "shading, painterly wood grain on the wheel, confident clean line work, "
        "harmonized warm tropical souvenir palette.  RESERVE clean negative space "
        "for a later slogan overlay, do not render any text.  ANIMATION FOCUS: "
        "ship's wheel slowly turning, gull tilting its head, small wake lines "
        "trailing behind the boat.  POLISHED ADULT-COMMERCIAL CARTOON MASCOT IS "
        "THE TARGET — dimensional shading, painterly fills, confident clean line "
        "work, modern souvenir-shop mascot polish (think Hawaiian-shirt shark "
        "with real form shadow, guitar-playing gator, Bigfoot surfer).  STILL NOT "
        "preschool kids-book flat, NOT 1930s rubber-hose, NOT Saturday-morning "
        "kids-TV, NOT chibi big-eye baby-mascot."
    ),
    "23 · Alligator with a guitar at a Florida tiki bar": (
        "A large alligator in sunglasses and a tropical-pattern Hawaiian shirt "
        "strumming a wooden acoustic guitar at a Florida beachfront tiki bar, "
        "thatched palm-frond roof, warm string-light canopy, a cocktail on the "
        "bar counter, palms and a warm coral sunset behind.  Polished "
        "adult-commercial cartoon character illustration — dimensional scale "
        "shading, painterly wood fills on the guitar, confident clean line work, "
        "warm tropical souvenir palette.  RESERVE clean negative space for a "
        "later slogan overlay, do not render any text.  ANIMATION FOCUS: "
        "alligator's fingers strumming the guitar, string lights softly "
        "twinkling, palm fronds swaying, warm sunset sky shifting.  POLISHED "
        "ADULT-COMMERCIAL CARTOON MASCOT IS THE TARGET — dimensional shading, "
        "painterly fills, confident clean line work, modern souvenir-shop mascot "
        "polish (think Hawaiian-shirt shark with real form shadow, guitar-playing "
        "gator, Bigfoot surfer).  STILL NOT preschool kids-book flat, NOT 1930s "
        "rubber-hose, NOT Saturday-morning kids-TV, NOT chibi big-eye "
        "baby-mascot."
    ),
    "24 · Shark in a Hawaiian shirt on a Florida beach": (
        "A confident cartoon shark standing upright on a sugar-white Florida "
        "beach wearing a tropical-pattern Hawaiian shirt and modern shades, "
        "holding a sweating tropical cocktail with a paper umbrella, palms "
        "silhouetted against a warm sunset, a beach towel and tote beside him. "
        "Polished adult-commercial cartoon character illustration — dimensional "
        "shark-skin shading, painterly shirt fills, confident clean line work, "
        "warm tropical souvenir palette.  RESERVE clean negative space for a "
        "later slogan overlay, do not render any text.  ANIMATION FOCUS: cocktail "
        "paper umbrella gently spinning, palm fronds swaying, warm sunset sky "
        "shifting.  POLISHED ADULT-COMMERCIAL CARTOON MASCOT IS THE TARGET — "
        "dimensional shading, painterly fills, confident clean line work, modern "
        "souvenir-shop mascot polish (think Hawaiian-shirt shark with real form "
        "shadow, guitar-playing gator, Bigfoot surfer).  STILL NOT preschool "
        "kids-book flat, NOT 1930s rubber-hose, NOT Saturday-morning kids-TV, NOT "
        "chibi big-eye baby-mascot."
    ),
    "25 · Cute baby sea turtle on a Florida shell line": (
        "A cute baby sea turtle with believable turtle anatomy (NOT chibi big-eye "
        "proportions) crawling across a long shell line of whelks and coquinas on "
        "a sugar-white Florida shore, a small wave washing up behind, sea oats on "
        "the dune.  Polished adult-commercial cartoon character illustration — "
        "dimensional shell and flipper shading, painterly sand fills, confident "
        "clean line work, warm tropical souvenir palette.  RESERVE clean negative "
        "space for a later slogan overlay, do not render any text.  ANIMATION "
        "FOCUS: baby turtle slowly crawling forward, gentle wave washing over the "
        "shell line, sea oats swaying.  POLISHED ADULT-COMMERCIAL CARTOON MASCOT "
        "IS THE TARGET — dimensional shading, painterly fills, confident clean "
        "line work, modern souvenir-shop mascot polish (think Hawaiian-shirt "
        "shark with real form shadow, guitar-playing gator, Bigfoot surfer). "
        "STILL NOT preschool kids-book flat, NOT 1930s rubber-hose, NOT "
        "Saturday-morning kids-TV, NOT chibi big-eye baby-mascot."
    ),
    "26 · Pelican with a bucket of key-lime pies": (
        "A pelican in a weathered dive-captain's cap clutching an oversized "
        "galvanized bucket brimming with tiny key-lime pie slices, one pie "
        "mid-flight in the air above the bucket, pastel Florida coastal clapboard "
        "hinted in the background.  Polished adult-commercial cartoon character "
        "illustration — dimensional feather shading, painterly pie fills, "
        "confident clean line work, warm tropical palette.  RESERVE clean "
        "negative space for a later slogan overlay, do not render any text. "
        "ANIMATION FOCUS: pie slices popping in and out of the bucket, a pie "
        "slowly arcing through the air, pelican's eye blinking.  POLISHED "
        "ADULT-COMMERCIAL CARTOON MASCOT IS THE TARGET — dimensional shading, "
        "painterly fills, confident clean line work, modern souvenir-shop mascot "
        "polish (think Hawaiian-shirt shark with real form shadow, guitar-playing "
        "gator, Bigfoot surfer).  STILL NOT preschool kids-book flat, NOT 1930s "
        "rubber-hose, NOT Saturday-morning kids-TV, NOT chibi big-eye "
        "baby-mascot."
    ),
    "27 · Daisy the dog on a Florida beach": (
        "A cheerful cartoon pet dog character (medium-size, relatable breed — "
        "think beach-loving family dog, NOT a niche exotic species) in a small "
        "tropical-pattern bandana trotting along a sugar-white Florida shore at "
        "golden hour, tongue out in a happy open-mouth pant, a tennis ball "
        "bouncing ahead of her in the wave wash, palms silhouetted behind. "
        "Polished adult-commercial cartoon character illustration — dimensional "
        "fur shading, painterly sand and water fills, confident clean line work, "
        "warm tropical souvenir palette.  RESERVE clean negative space for a "
        "later slogan overlay, do not render any text.  ANIMATION FOCUS: dog "
        "trotting forward, tennis ball bouncing, wavelets washing the sand, palms "
        "gently swaying.  POLISHED ADULT-COMMERCIAL CARTOON MASCOT IS THE TARGET "
        "— dimensional shading, painterly fills, confident clean line work, "
        "modern souvenir-shop mascot polish (think Hawaiian-shirt shark with real "
        "form shadow, guitar-playing gator, Bigfoot surfer).  STILL NOT preschool "
        "kids-book flat, NOT 1930s rubber-hose, NOT Saturday-morning kids-TV, NOT "
        "chibi big-eye baby-mascot."
    ),

    # --- Realistic Nature & Wildlife (7) — painterly realistic wildlife -----------------------------------------------------
    "28 · Sea turtle over a Florida reef": (
        "A sea turtle gliding over a Florida reef of living coral colonies, small "
        "reef fish scattering past, bright sun caustics raking a sandy channel "
        "between coral heads.  Documentary-grade painted realism — believable "
        "turtle anatomy, honest underwater light, harmonized tropical reef "
        "palette.  Reserve clean negative space for a later slogan overlay. "
        "ANIMATION FOCUS: turtle gently flapping its front flippers, reef fish "
        "darting, sun caustics shimmering on the sand.  STRICTLY NOT preschool "
        "kids-book cartoon, NOT 1930s rubber-hose, NOT Saturday-morning kids-TV, "
        "NOT chibi big-eye baby-mascot, NOT distressed paper, NOT halftone-retro."
    ),
    "29 · Dolphin pod at a Florida Gulf dawn": (
        "A dolphin pod cresting a glassy Gulf of Mexico at first light off a "
        "Florida Gulf-coast shoreline, a palm-lined horizon far behind, a soft "
        "pink-peach sunrise above.  Naturalist painted realism — believable "
        "dolphin anatomy, honest water surface, harmonized warm tropical palette. "
        "Reserve clean negative space for a later slogan overlay.  ANIMATION "
        "FOCUS: dolphins cresting and diving in a gentle staggered loop, small "
        "wake lines spreading, warm sunrise sky slowly shifting.  STRICTLY NOT "
        "preschool kids-book cartoon, NOT 1930s rubber-hose, NOT Saturday-morning "
        "kids-TV, NOT chibi big-eye baby-mascot, NOT distressed paper, NOT "
        "halftone-retro."
    ),
    "30 · Alligator on an Everglades lily-pad bank": (
        "A large alligator sunning motionless on a lily-pad-studded blackwater "
        "bank in the Florida Everglades, sawgrass prairie behind, palms on the "
        "horizon under a humid Florida sky.  Documentary-grade painted realism — "
        "believable alligator scale pattern, realistic wet sun-speculars, honest "
        "Everglades light.  Reserve clean negative space for a later slogan "
        "overlay.  ANIMATION FOCUS: alligator slowly blinking one eye, ripples "
        "spreading across the lily pads, sawgrass swaying in the breeze. "
        "STRICTLY NOT preschool kids-book cartoon, NOT 1930s rubber-hose, NOT "
        "Saturday-morning kids-TV, NOT chibi big-eye baby-mascot, NOT distressed "
        "paper, NOT halftone-retro."
    ),
    "31 · Manatee mother and calf in clear Florida water": (
        "A manatee mother nuzzling her calf in clear aquamarine Florida spring "
        "water, eelgrass gently swaying below, sun shafts cutting down through "
        "palms above.  Documentary-grade painted realism — believable manatee "
        "anatomy, honest underwater behavior, harmonized aquamarine-and-gold "
        "palette.  Reserve clean negative space for a later slogan overlay. "
        "ANIMATION FOCUS: manatees gently drifting side-to-side, eelgrass "
        "swaying, sun shafts softly shimmering.  STRICTLY NOT preschool kids-book "
        "cartoon, NOT 1930s rubber-hose, NOT Saturday-morning kids-TV, NOT chibi "
        "big-eye baby-mascot, NOT distressed paper, NOT halftone-retro."
    ),
    "32 · Pelican with a tropical cocktail at sunset": (
        "A Florida pelican perched on a weathered wooden pier-piling at warm "
        "coral sunset holding a tall sweating tropical cocktail in its beak (a "
        "lighthearted souvenir premise rendered as painterly realism, not cartoon "
        "mascot), pastel Florida clapboard hinted on the far shore, a palm on one "
        "side.  Painterly-realistic nature illustration — believable pelican "
        "anatomy and feather render, honest golden-hour light, harmonized warm "
        "tropical palette.  Reserve clean negative space for a later slogan "
        "overlay.  ANIMATION FOCUS: pelican's throat-pouch gently bobbing, "
        "cocktail garnish swaying, condensation trickling down the glass, warm "
        "sunset sky shifting.  STRICTLY NOT preschool kids-book cartoon, NOT "
        "1930s rubber-hose, NOT Saturday-morning kids-TV, NOT chibi big-eye "
        "baby-mascot, NOT distressed paper, NOT halftone-retro."
    ),
    "33 · Flamingos relaxing in Adirondack chairs at sunset": (
        "Two Florida pink flamingos standing next to matching weathered pastel "
        "Adirondack chairs on a sugar-white Florida beach at warm coral sunset (a "
        "lighthearted souvenir premise rendered as painterly realism, not cartoon "
        "mascot), palms silhouetted behind, a tall cocktail on one chair's wide "
        "arm.  Painterly-realistic nature illustration — believable flamingo "
        "anatomy and feather render, honest golden-hour light, harmonized warm "
        "tropical souvenir palette.  Reserve clean negative space for a later "
        "slogan overlay.  ANIMATION FOCUS: flamingos gently shifting weight from "
        "foot to foot, a single feather drifting, palm fronds swaying, warm "
        "sunset sky shifting.  STRICTLY NOT preschool kids-book cartoon, NOT "
        "1930s rubber-hose, NOT Saturday-morning kids-TV, NOT chibi big-eye "
        "baby-mascot, NOT distressed paper, NOT halftone-retro."
    ),
    "34 · Octopus in a Florida reef crevice": (
        "An octopus peering out of a Florida reef crevice, tentacles draped "
        "across the coral, a couple of small reef fish suspended nearby in clear "
        "blue water, sun shafts above.  Documentary-grade painted realism — "
        "believable octopus skin texture with subtle color-shifting "
        "chromatophores, honest underwater light.  Reserve clean negative space "
        "for a later slogan overlay.  ANIMATION FOCUS: octopus tentacles slowly "
        "undulating, a subtle skin-color pulse, reef fish gently swimming. "
        "STRICTLY NOT preschool kids-book cartoon, NOT 1930s rubber-hose, NOT "
        "Saturday-morning kids-TV, NOT chibi big-eye baby-mascot, NOT distressed "
        "paper, NOT halftone-retro."
    ),

    # --- Modern Souvenir Poster (5) — retro pop, Miami, Everglades, text -----------------------------------------------------
    "35 · Pink convertible cruising a Florida palm-lined road": (
        "A modern pastel-pink convertible (vintage-Florida-cruise feel, rendered "
        "contemporary not antique) rolling along a palm-lined Florida coastal "
        "highway at warm coral sunset, palm tops above, a hint of pastel coastal "
        "clapboard in the background, an aquamarine ocean glimpse between palms. "
        "Premium modern illustrated souvenir postcard — polished commercial "
        "illustration, warm tropical souvenir palette, subtle nostalgic undertone "
        "(no 1950s cosplay, no distressed paper).  Reserve clean negative space "
        "for a later slogan overlay.  ANIMATION FOCUS: convertible rolling slowly "
        "forward, palm tops swaying, warm sunset sky gently shifting.  STRICTLY "
        "NOT preschool kids-book cartoon, NOT 1930s rubber-hose, NOT "
        "Saturday-morning kids-TV, NOT chibi big-eye baby-mascot, NOT distressed "
        "paper, NOT halftone-retro."
    ),
    "36 · Miami Art Deco neon night": (
        "A modern illustrated Miami Beach / Ocean Drive night — the pastel Art "
        "Deco hotel strip glowing with warm neon tubes in turquoise, magenta and "
        "coral, royal palms lit from below, a couple walking past in contemporary "
        "fashion, reflections wobbling in the wet sidewalk.  Premium modern "
        "illustrated souvenir postcard — polished commercial illustration, warm "
        "nocturnal souvenir palette, Miami Vice nostalgia kept subtle and classy. "
        "Reserve clean negative space for a later slogan overlay.  ANIMATION "
        "FOCUS: neon sign tubes softly pulsing in sync, palms gently swaying, a "
        "lone taxi rolling past in the background.  STRICTLY NOT preschool "
        "kids-book cartoon, NOT 1930s rubber-hose, NOT Saturday-morning kids-TV, "
        "NOT chibi big-eye baby-mascot, NOT distressed paper, NOT halftone-retro."
    ),
    "37 · Everglades airboat at golden hour": (
        "A modern Florida Everglades airboat gliding across a sunlit sawgrass "
        "prairie at golden hour, the big rear propeller fan silhouetted against "
        "the low sun, sparse palms on the horizon, a distant alligator "
        "surface-ripple in the sawgrass.  Premium modern illustrated souvenir "
        "postcard — polished commercial illustration, warm tropical palette, "
        "subtle nostalgic undertone.  Reserve clean negative space for a later "
        "slogan overlay.  ANIMATION FOCUS: airboat propeller fan spinning, "
        "sawgrass rippling in the prop wash, warm golden sky slowly shifting. "
        "STRICTLY NOT preschool kids-book cartoon, NOT 1930s rubber-hose, NOT "
        "Saturday-morning kids-TV, NOT chibi big-eye baby-mascot, NOT distressed "
        "paper, NOT halftone-retro."
    ),
    "38 · Stay Salty Stay Weird Florida text poster": (
        "A minimal text-forward modern Florida souvenir postcard — mostly clean "
        "warm off-white background with a few small iconic Florida graphic "
        "accents (a small palm-silhouette, a small sun-disc, a small flip-flop, a "
        "small wave-line, a tiny pink flamingo silhouette) scattered around "
        "generous open space, all in a harmonized warm tropical souvenir palette. "
        "Premium modern illustrated souvenir postcard — polished contemporary "
        "composition, subtle nostalgic undertone, deliberately typographic in "
        "feel even though no actual letters are rendered.  RESERVE a LARGE clean "
        "central area of the postcard for a later slogan overlay (this one is a "
        "text-focused card), do not render any letters, words, or hand-lettered "
        "type.  ANIMATION FOCUS: accent palm softly swaying, tiny sun-disc slowly "
        "pulsing, wave-line gently rolling across the frame.  STRICTLY NOT "
        "preschool kids-book cartoon, NOT 1930s rubber-hose, NOT Saturday-morning "
        "kids-TV, NOT chibi big-eye baby-mascot, NOT distressed paper, NOT "
        "halftone-retro."
    ),
    "39 · Beachin in the Sunshine State text poster": (
        "A second minimal text-forward modern Florida souvenir postcard — mostly "
        "clean warm cream background with a single medium-size central graphic "
        "hero element (a curled surfboard, or a small striped beach umbrella, or "
        "a folded beach chair), plus a thin warm horizon line and a minimal "
        "sun-disc, all in a harmonized warm tropical souvenir palette.  Premium "
        "modern illustrated souvenir postcard — polished contemporary "
        "composition, subtle nostalgic undertone, deliberately typographic in "
        "feel even though no actual letters are rendered.  RESERVE a LARGE clean "
        "area above the hero element for a later slogan overlay (this one is a "
        "text-focused card), do not render any letters, words, or hand-lettered "
        "type.  ANIMATION FOCUS: hero element gently shifting (umbrella flapping, "
        "or surfboard wobbling), sun-disc slowly pulsing, a thin wave-line "
        "rolling.  STRICTLY NOT preschool kids-book cartoon, NOT 1930s "
        "rubber-hose, NOT Saturday-morning kids-TV, NOT chibi big-eye "
        "baby-mascot, NOT distressed paper, NOT halftone-retro."
    ),

    # --- Vibrant Hero Digital Illustration (4) -----------------------------------------------------
    "40 · Great white breach against a Florida storm sky": (
        "A great white shark exploding out of a stormy Florida Gulf wave at "
        "full-body apex, full-bodied painterly hero illustration with saturated "
        "teal-and-gold splash energy, dramatic cinematic backlight, a faint "
        "sugar-white shoreline barely visible through the sea spray.  Editorial "
        "magazine-cover polish — mature commercial illustration, no kids-book "
        "shark face.  Reserve clean negative space for a later slogan overlay. "
        "ANIMATION FOCUS: shark held at mid-breach for a beat then continuing "
        "upward, splash droplets flying outward, storm sky softly roiling behind. "
        "STRICTLY NOT preschool kids-book cartoon, NOT 1930s rubber-hose, NOT "
        "Saturday-morning kids-TV, NOT chibi big-eye baby-mascot, NOT distressed "
        "paper, NOT halftone-retro."
    ),
    "41 · Hammerhead school patrolling a Florida reef at sunset": (
        "A V-formation school of hammerhead sharks patrolling a Florida reef "
        "drop-off at golden hour, dramatic vertical sun shafts spiking through "
        "clear blue water, a scattering baitball above them.  Painterly editorial "
        "hero illustration — saturated teal-and-gold palette, mature commercial "
        "illustration.  Reserve clean negative space for a later slogan overlay. "
        "ANIMATION FOCUS: hammerhead school slowly cruising forward in formation, "
        "sun shafts shimmering, baitball gently parting as the school glides "
        "through.  STRICTLY NOT preschool kids-book cartoon, NOT 1930s "
        "rubber-hose, NOT Saturday-morning kids-TV, NOT chibi big-eye "
        "baby-mascot, NOT distressed paper, NOT halftone-retro."
    ),
    "42 · Dolphin pod jumping at sunrise": (
        "A dolphin pod launching and twisting mid-air above a glassy Florida Gulf "
        "wave at sunrise, a sugar-white shoreline barely visible on the horizon, "
        "painterly editorial hero illustration with saturated teal-and-gold "
        "splash energy.  Mature commercial illustration.  Reserve clean negative "
        "space for a later slogan overlay.  ANIMATION FOCUS: multiple dolphins "
        "jumping in a staggered loop, splash droplets flying, warm sunrise sky "
        "gently shifting.  STRICTLY NOT preschool kids-book cartoon, NOT 1930s "
        "rubber-hose, NOT Saturday-morning kids-TV, NOT chibi big-eye "
        "baby-mascot, NOT distressed paper, NOT halftone-retro."
    ),
    "43 · Skunk Ape silhouette at cypress dawn": (
        "Florida Skunk Ape (Florida Bigfoot) silhouetted against a warm glowing "
        "sunrise behind Everglades cypress mist at first light, sawgrass prairie "
        "at its feet, softly glowing eyes.  Painterly editorial hero illustration "
        "— eerie but majestic, mature commercial finish, harmonized warm palette. "
        "Reserve clean negative space for a later slogan overlay.  ANIMATION "
        "FOCUS: morning mist slowly drifting, sun softly rising behind the "
        "cypress, creature's eye-glow pulsing subtly.  STRICTLY NOT preschool "
        "kids-book cartoon, NOT 1930s rubber-hose, NOT Saturday-morning kids-TV, "
        "NOT chibi big-eye baby-mascot, NOT distressed paper, NOT halftone-retro."
    ),

    # --- Cinematic Digital Painting (3) -----------------------------------------------------
    "44 · Shark through vertical sun shafts": (
        "A shark gliding through vertical sun shafts cutting down into deep "
        "Florida reef water, suspended particulate, a small scattering baitball "
        "above, faint reef structure below.  Cinematic digital painting — "
        "dimensional painterly hero illustration, editorial dive-magazine finish, "
        "harmonized teal-and-gold underwater palette.  Reserve clean negative "
        "space for a later slogan overlay.  ANIMATION FOCUS: shark slowly "
        "cruising forward through the sun shafts, shafts softly shimmering, "
        "baitball scattering gently above.  STRICTLY NOT preschool kids-book "
        "cartoon, NOT 1930s rubber-hose, NOT Saturday-morning kids-TV, NOT chibi "
        "big-eye baby-mascot, NOT distressed paper, NOT halftone-retro."
    ),
    "45 · Skunk Ape stepping out of cypress at dawn": (
        "Florida Skunk Ape (Florida Bigfoot) stepping out of a misty Everglades "
        "cypress stand at first light, sawgrass prairie at its feet, softly "
        "glowing eyes, warm sunrise filtering through the trees.  Cinematic "
        "digital painting — dimensional painterly hero illustration, cinematic "
        "film-poster lighting, eerie but majestic.  Reserve clean negative space "
        "for a later slogan overlay.  ANIMATION FOCUS: morning mist slowly "
        "drifting, sawgrass swaying in the breeze, warm sunrise sky softly "
        "shifting behind the creature.  STRICTLY NOT preschool kids-book cartoon, "
        "NOT 1930s rubber-hose, NOT Saturday-morning kids-TV, NOT chibi big-eye "
        "baby-mascot, NOT distressed paper, NOT halftone-retro."
    ),
    "46 · Dolphin mid-arc over a sunrise wave": (
        "A dolphin mid-arc over a glassy translucent Florida sunrise wave, "
        "early-morning Atlantic sun glinting off its wet skin, a particulate "
        "splash trail.  Cinematic digital painting — dimensional painterly hero "
        "illustration, cinematic film-poster lighting, harmonized "
        "warm-teal-and-gold palette.  Reserve clean negative space for a later "
        "slogan overlay.  ANIMATION FOCUS: dolphin arcing up and diving back in a "
        "continuous loop, splash droplets flying outward, the wave face gently "
        "translating.  STRICTLY NOT preschool kids-book cartoon, NOT 1930s "
        "rubber-hose, NOT Saturday-morning kids-TV, NOT chibi big-eye "
        "baby-mascot, NOT distressed paper, NOT halftone-retro."
    ),

    # --- Soft Illustrated Painting (2) -----------------------------------------------------
    "47 · Softly painted axolotl pair": (
        "Two pink axolotls drifting side-by-side through a sun-dappled aquamarine "
        "Florida spring shallow, sun shafts cutting through palms above. "
        "Gallery-grade refined painterly illustration — mature watercolor / "
        "gouache character, confident brush economy, visible paper texture, "
        "believable axolotl anatomy.  NOT a children's-book or nursery style; "
        "collectible fine-art Florida souvenir painting for adult buyers. "
        "Reserve clean negative space for a later slogan overlay.  ANIMATION "
        "FOCUS: axolotls gently drifting forward, gills fluttering, sun shafts "
        "softly shimmering.  STRICTLY NOT preschool kids-book cartoon, NOT 1930s "
        "rubber-hose, NOT Saturday-morning kids-TV, NOT chibi big-eye "
        "baby-mascot, NOT distressed paper, NOT halftone-retro."
    ),
    "48 · Sea turtle hatchlings under moonlight": (
        "A clutch of sea-turtle hatchlings emerging from a moonlit nest on a "
        "sugar-white Florida dune, scrambling toward the silvered Atlantic surf, "
        "sea oats and dune-fence silhouette behind, a warm rising moon painting "
        "the sky blue-silver.  Gallery-grade refined painterly illustration — "
        "mature gouache / watercolor character, moody nocturne palette, visible "
        "paper texture, believable hatchling anatomy.  NOT a children's-book or "
        "nursery style; collectible fine-art Florida souvenir painting for adult "
        "buyers.  Reserve clean negative space for a later slogan overlay. "
        "ANIMATION FOCUS: hatchlings slowly scrambling across the sand toward the "
        "surf, sea oats gently swaying, moon softly shimmering on the distant "
        "water.  STRICTLY NOT preschool kids-book cartoon, NOT 1930s rubber-hose, "
        "NOT Saturday-morning kids-TV, NOT chibi big-eye baby-mascot, NOT "
        "distressed paper, NOT halftone-retro."
    ),

    "Blank custom prompt": "",
}

# Auto-tag map: preset name -> design template.  When the user picks a preset
# in the image designer, the UI looks this up and switches the template
# selection accordingly (and then picks the scoped style preset below).
PROMPT_PRESET_TEMPLATES: dict[str, str] = {
    "01 · Painterly pirate woman on a ship deck": "3D Vacation Scenes with Humans",
    "02 · Painterly beach-pinup woman at Florida sunset": "3D Vacation Scenes with Humans",
    "03 · Painterly jet-ski couple at a Florida sunset": "3D Vacation Scenes with Humans",
    "04 · Painterly yoga woman at a Florida sunset": "3D Vacation Scenes with Humans",
    "05 · Mermaid on a rock at Florida sunset": "3D Vacation Scenes with Humans",
    "06 · Barefoot beach wedding at Florida sunset": "3D Vacation Scenes with Humans",
    "07 · Family beach day on a Florida coast": "3D Vacation Scenes with Humans",
    "08 · Sunrise surfer walking a Florida beach": "3D Vacation Scenes with Humans",
    "09 · Couple at a Florida oceanfront pool": "3D Vacation Scenes with Humans",
    "10 · Catamaran friends at Florida sunset": "3D Vacation Scenes with Humans",
    "11 · Snorkeler eye-to-eye with a sea turtle": "3D Vacation Scenes with Humans",
    "12 · Paddleboarder over a manatee pair": "3D Vacation Scenes with Humans",

    "13 · Yoga-woman silhouette at Florida sunset": "Graphic Editorial Poster",
    "14 · Yoga group silhouettes at Florida sunset": "Graphic Editorial Poster",
    "15 · Biker silhouette at Florida sunset": "Graphic Editorial Poster",
    "16 · Silhouette surfer toward a Florida sunset": "Graphic Editorial Poster",
    "17 · Sailboat silhouette — Paradise Found": "Graphic Editorial Poster",
    "18 · Flamingo on a warm Florida gradient": "Graphic Editorial Poster",
    "19 · Save-the-Turtles Florida vintage stamp": "Graphic Editorial Poster",

    "20 · Skunk Ape with a mango popsicle": "Vector Commercial Illustration",
    "21 · Skunk Ape in Hawaiian shirt with coconut cocktail": "Vector Commercial Illustration",
    "22 · Alligator captain at the ship's wheel": "Vector Commercial Illustration",
    "23 · Alligator with a guitar at a Florida tiki bar": "Vector Commercial Illustration",
    "24 · Shark in a Hawaiian shirt on a Florida beach": "Vector Commercial Illustration",
    "25 · Cute baby sea turtle on a Florida shell line": "Vector Commercial Illustration",
    "26 · Pelican with a bucket of key-lime pies": "Vector Commercial Illustration",
    "27 · Daisy the dog on a Florida beach": "Vector Commercial Illustration",

    "28 · Sea turtle over a Florida reef": "Realistic Nature & Wildlife",
    "29 · Dolphin pod at a Florida Gulf dawn": "Realistic Nature & Wildlife",
    "30 · Alligator on an Everglades lily-pad bank": "Realistic Nature & Wildlife",
    "31 · Manatee mother and calf in clear Florida water": "Realistic Nature & Wildlife",
    "32 · Pelican with a tropical cocktail at sunset": "Realistic Nature & Wildlife",
    "33 · Flamingos relaxing in Adirondack chairs at sunset": "Realistic Nature & Wildlife",
    "34 · Octopus in a Florida reef crevice": "Realistic Nature & Wildlife",

    "35 · Pink convertible cruising a Florida palm-lined road": "Modern Souvenir Poster",
    "36 · Miami Art Deco neon night": "Modern Souvenir Poster",
    "37 · Everglades airboat at golden hour": "Modern Souvenir Poster",
    "38 · Stay Salty Stay Weird Florida text poster": "Modern Souvenir Poster",
    "39 · Beachin in the Sunshine State text poster": "Modern Souvenir Poster",

    "40 · Great white breach against a Florida storm sky": "Vibrant Hero Digital Illustration",
    "41 · Hammerhead school patrolling a Florida reef at sunset": "Vibrant Hero Digital Illustration",
    "42 · Dolphin pod jumping at sunrise": "Vibrant Hero Digital Illustration",
    "43 · Skunk Ape silhouette at cypress dawn": "Vibrant Hero Digital Illustration",

    "44 · Shark through vertical sun shafts": "Cinematic Digital Painting",
    "45 · Skunk Ape stepping out of cypress at dawn": "Cinematic Digital Painting",
    "46 · Dolphin mid-arc over a sunrise wave": "Cinematic Digital Painting",

    "47 · Softly painted axolotl pair": "Soft Illustrated Painting",
    "48 · Sea turtle hatchlings under moonlight": "Soft Illustrated Painting",

    "Blank custom prompt": "",
}

# Auto-tag map: preset name -> scoped style preset inside its template.
PROMPT_PRESET_STYLE_PRESETS: dict[str, str] = {
    "01 · Painterly pirate woman on a ship deck": "Tourist selfie moment",
    "02 · Painterly beach-pinup woman at Florida sunset": "Aspirational couple / family vacation",
    "03 · Painterly jet-ski couple at a Florida sunset": "Aspirational couple / family vacation",
    "04 · Painterly yoga woman at a Florida sunset": "Tourist selfie moment",
    "05 · Mermaid on a rock at Florida sunset": "Stylized human + painted animal duo",
    "06 · Barefoot beach wedding at Florida sunset": "Aspirational couple / family vacation",
    "07 · Family beach day on a Florida coast": "Aspirational couple / family vacation",
    "08 · Sunrise surfer walking a Florida beach": "Charter-boat hero shot",
    "09 · Couple at a Florida oceanfront pool": "Aspirational couple / family vacation",
    "10 · Catamaran friends at Florida sunset": "Aspirational couple / family vacation",
    "11 · Snorkeler eye-to-eye with a sea turtle": "Dive-trip buddy hybrid",
    "12 · Paddleboarder over a manatee pair": "Stylized human + painted animal duo",

    "13 · Yoga-woman silhouette at Florida sunset": "Palm-silhouette editorial",
    "14 · Yoga group silhouettes at Florida sunset": "Palm-silhouette editorial",
    "15 · Biker silhouette at Florida sunset": "Clean modern graphic",
    "16 · Silhouette surfer toward a Florida sunset": "Clean modern graphic",
    "17 · Sailboat silhouette — Paradise Found": "Palm-silhouette editorial",
    "18 · Flamingo on a warm Florida gradient": "Warm gradient hero",
    "19 · Save-the-Turtles Florida vintage stamp": "Subtle classic undertone",

    "20 · Skunk Ape with a mango popsicle": "Character gag postcard",
    "21 · Skunk Ape in Hawaiian shirt with coconut cocktail": "Modern Illustrator postcard",
    "22 · Alligator captain at the ship's wheel": "Modern Illustrator postcard",
    "23 · Alligator with a guitar at a Florida tiki bar": "Tiki-bar mascot vector",
    "24 · Shark in a Hawaiian shirt on a Florida beach": "Character gag postcard",
    "25 · Cute baby sea turtle on a Florida shell line": "Souvenir-tee vector",
    "26 · Pelican with a bucket of key-lime pies": "Souvenir-tee vector",
    "27 · Daisy the dog on a Florida beach": "Character gag postcard",

    "28 · Sea turtle over a Florida reef": "Underwater marine realism",
    "29 · Dolphin pod at a Florida Gulf dawn": "Documentary wildlife painting",
    "30 · Alligator on an Everglades lily-pad bank": "Everglades & mangrove naturalism",
    "31 · Manatee mother and calf in clear Florida water": "Freshwater spring realism",
    "32 · Pelican with a tropical cocktail at sunset": "Documentary wildlife painting",
    "33 · Flamingos relaxing in Adirondack chairs at sunset": "Coastal shorebird naturalism",
    "34 · Octopus in a Florida reef crevice": "Underwater marine realism",

    "35 · Pink convertible cruising a Florida palm-lined road": "Bold contemporary travel poster",
    "36 · Miami Art Deco neon night": "Bold contemporary travel poster",
    "37 · Everglades airboat at golden hour": "Modern illustrated postcard",
    "38 · Stay Salty Stay Weird Florida text poster": "Clean beach-shop souvenir",
    "39 · Beachin in the Sunshine State text poster": "Clean beach-shop souvenir",

    "40 · Great white breach against a Florida storm sky": "Saturated splash hero",
    "41 · Hammerhead school patrolling a Florida reef at sunset": "Underwater sunbeam drama",
    "42 · Dolphin pod jumping at sunrise": "Saturated splash hero",
    "43 · Skunk Ape silhouette at cypress dawn": "Editorial painterly apex",

    "44 · Shark through vertical sun shafts": "Underwater painted drama",
    "45 · Skunk Ape stepping out of cypress at dawn": "Cinematic painted scene",
    "46 · Dolphin mid-arc over a sunrise wave": "Dimensional painterly hero",

    "47 · Softly painted axolotl pair": "Gallery-grade watercolor",
    "48 · Sea turtle hatchlings under moonlight": "Moonlight painted nocturne",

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


def get_prompt_preset_template(preset_name: str) -> str:
    """Return the design template the preset is tagged to, or '' for an untagged preset."""
    return PROMPT_PRESET_TEMPLATES.get(preset_name, "") or ""


def get_prompt_preset_style(preset_name: str) -> str:
    """Return the scoped style preset the preset is tagged to, or '' for an untagged preset."""
    return PROMPT_PRESET_STYLE_PRESETS.get(preset_name, "") or ""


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
        CONTEMPORARY_FINISH_RULE,
        FLORIDA_LOCATION_RULE,
        ANIMATION_READY_RULE,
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


# ── 3D toy animation ─────────────────────────────────────────────
# Guidance prepended to the user's animation prompt when the source is a
# rendered 3D model rather than a postcard scene.  Steers the video model
# toward character-style motion (breathing, head turns, arm gestures,
# mouth movement) instead of postcard scenery motion.
TOY_ANIMATION_GUIDANCE = (
    "Source subject: a single 3D printed toy / figurine rendered on a flat "
    "chroma stage.  Animate the toy as a character coming to life — gentle "
    "idle breathing rhythm, subtle weight shift, head turn or nod, arm or "
    "limb gesture, mouth open / close if the figure has a face, eye blink "
    "if eyes are visible.  Preserve the toy's silhouette, proportions, and "
    "surface colors frame-to-frame so it stays recognisably the same "
    "physical object.  Motion must be loopable, contained within the frame, "
    "and never travel off the chroma stage.  Do not regenerate the figure, "
    "change its identity, add scenery, or replace the chroma background — "
    "only the toy moves; the stage behind it stays flat and clean."
)


def build_3d_toy_animation_prompt(user_text: str) -> str:
    """Compose the toy-flavored animation prompt fed into the video pipeline.

    The toy workspace calls this to augment the raw textarea content with
    character-animation guidance before passing the result to the existing
    ``build_ar_video_prompt`` flow.
    """
    cleaned = (user_text or "").strip()
    if not cleaned:
        cleaned = "Idle character animation — the toy comes gently to life."
    return f"{TOY_ANIMATION_GUIDANCE}\n\nDirection: {cleaned}"
