"""
JARVIS theme override for Vizualize Studio.

This module re-skins the entire Streamlit app to match the JARVIS HUD
aesthetic without changing any business logic.

How it works
------------
The existing 2,700-line CSS in `inject_app_styles()` cascades from a small set
of `:root` CSS variables (`--hot`, `--cool`, `--base-0..3`, `--text-0..2`,
`--font-display`, `--font-sans`, etc.).  By overriding those variable values
with a higher-specificity declaration at the END of the cascade, the whole
look swaps.  No structural changes, no broken selectors.

On top of that, this module adds:
- HUD structural primitives (status pulse bar, crosshair corners, hud-card)
- Restyled Streamlit primitives (button, selectbox, text_input, slider,
  file_uploader, tabs, expander, metric)
- Animated background grid + radial glow blobs
- Space Grotesk display font (Studio was using Unbounded)

Usage
-----
Call `inject_jarvis_overrides()` from inside `inject_app_styles()` AFTER the
existing `st.markdown(..., unsafe_allow_html=True)` block.
"""

from __future__ import annotations

import streamlit as st


# ─── JARVIS palette ─────────────────────────────────────────────────────────
# Mirrors app/templates/base.html exactly so JARVIS and Studio share one look.

JARVIS_FONTS_LINK = (
    "https://fonts.googleapis.com/css2?"
    "family=Inter:wght@300;400;500;600;700;800;900"
    "&family=JetBrains+Mono:wght@400;600;700"
    "&family=Space+Grotesk:wght@500;600;700&display=swap"
)


_JARVIS_OVERRIDE_CSS = """<style id="jarvis-studio-overrides">
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800;900&family=JetBrains+Mono:wght@400;600;700&family=Space+Grotesk:wght@500;600;700&display=swap');

/* JARVIS overrides — re-skin Studio to match JARVIS HUD aesthetic.
   Layered AFTER the existing inject_app_styles so this wins the cascade. */

html, body, .stApp, [data-testid="stAppViewContainer"], :root {
    /* Primary accents — cyan/pink duo replaces gold/champagne */
    --hot:        #67E8F9 !important;
    --cool:       #A5F3FC !important;
    --hot-dim:    rgba(103, 232, 249, 0.22) !important;
    --cool-dim:   rgba(165, 243, 252, 0.22) !important;
    --hot-glow:   rgba(103, 232, 249, 0.55) !important;
    --cool-glow:  rgba(165, 243, 252, 0.55) !important;
    --duo:        linear-gradient(135deg, #A5F3FC 0%, #67E8F9 50%, #3B82F6 100%) !important;
    --duo-soft:   linear-gradient(135deg, rgba(165,243,252,.18) 0%, rgba(103,232,249,.18) 100%) !important;

    /* Surface stack — JARVIS midnight navy */
    --base-0:     #050810 !important;
    --base-1:     #0B1020 !important;
    --base-2:     #141C30 !important;
    --base-3:     #1E2946 !important;

    /* Glass cards */
    --glass-tint:    rgba(20, 28, 48, 0.60) !important;
    --glass-border:  rgba(103, 232, 249, 0.18) !important;
    --glass-edge:    linear-gradient(135deg,
                       rgba(165,243,252,0.28) 0%,
                       rgba(167,139,250,0.10) 50%,
                       rgba(103,232,249,0.28) 100%) !important;
    --glass-shadow:  0 22px 70px -12px rgba(0, 0, 0, 0.75),
                     0 0 0 1px rgba(103, 232, 249, 0.10),
                     0 2px 0 inset rgba(255, 255, 255, 0.04) !important;

    /* Text — cool slate hierarchy */
    --text-0:     #F8FAFC !important;
    --text-1:     #CBD5E1 !important;
    --text-2:     #7B8AB0 !important;

    /* Status */
    --danger:     #F87171 !important;
    --warn:       #F59E0B !important;
    --success:    #34D399 !important;

    /* Typography — Space Grotesk + Inter + JetBrains Mono (JARVIS stack) */
    --font-display: 'Space Grotesk', 'Inter', system-ui, sans-serif !important;
    --font-sans:    'Inter', system-ui, sans-serif !important;
    --font-mono:    'JetBrains Mono', ui-monospace, monospace !important;

    /* Compat aliases — every downstream `--pt-*` reference re-skins automatically */
    --pt-bg-0: var(--base-0) !important; --pt-bg-1: var(--base-1) !important;
    --pt-bg-2: var(--base-2) !important; --pt-bg-3: var(--base-3) !important;
    --pt-panel: var(--glass-tint) !important; --pt-panel-strong: var(--base-2) !important;
    --pt-glass: var(--glass-tint) !important; --pt-glass-strong: var(--base-2) !important;
    --pt-text-0: var(--text-0) !important; --pt-text-1: var(--text-1) !important;
    --pt-text-2: var(--text-2) !important; --pt-text-3: var(--text-2) !important;
    --pt-border: var(--glass-border) !important;
    --pt-border-strong: rgba(103,232,249,0.28) !important;
    --pt-border-glow: var(--hot-glow) !important;
    --pt-accent: var(--hot) !important; --pt-accent-2: var(--cool) !important;
    --pt-accent-glass: var(--hot-dim) !important;
    --pt-pink-glass: rgba(244, 114, 182, 0.18) !important;
    --pt-gold: var(--hot) !important; --pt-gold-light: var(--cool) !important;
    --pt-rose: var(--danger) !important; --pt-lilac: #A78BFA !important;

    --accent: var(--hot) !important;
    --accent-lit: var(--cool) !important;
    --accent-dim: var(--hot-dim) !important;
    --accent-glow: var(--hot-glow) !important;
}

/* ═══ Living background — JARVIS midnight + glow blobs + grid ═══════════ */
html body,
html body .stApp,
html body [data-testid="stAppViewContainer"] {
    background:
        radial-gradient(ellipse at 18% 8%, rgba(103, 232, 249, 0.10) 0%, transparent 45%),
        radial-gradient(ellipse at 82% 92%, rgba(167, 139, 250, 0.08) 0%, transparent 45%),
        radial-gradient(ellipse at 50% 60%, rgba(59, 130, 246, 0.06) 0%, transparent 55%),
        linear-gradient(180deg, #050810 0%, #0B1020 50%, #050810 100%) fixed !important;
    background-color: #050810 !important;
}

/* Subtle grid overlay */
html body [data-testid="stAppViewContainer"]::before {
    content: '';
    position: fixed; inset: 0;
    background-image:
        linear-gradient(rgba(103, 232, 249, 0.025) 1px, transparent 1px),
        linear-gradient(90deg, rgba(103, 232, 249, 0.025) 1px, transparent 1px);
    background-size: 40px 40px;
    pointer-events: none; z-index: 0;
}

/* Vignette */
html body [data-testid="stAppViewContainer"]::after {
    content: '';
    position: fixed; inset: 0;
    background: radial-gradient(ellipse at center, transparent 40%, rgba(0,0,0,0.45) 100%);
    pointer-events: none; z-index: 0;
}

/* Make sure content stays above the bg layers */
section.main, .main, [data-testid="stMainBlockContainer"] { position: relative; z-index: 1; }

/* ═══ Typography ═════════════════════════════════════════════════════════ */
html, body, .stApp, [data-testid="stAppViewContainer"],
html body, html body * {
    font-family: 'Inter', system-ui, sans-serif;
}
.stApp h1, .stApp h2, .stApp h3, .stApp h4 {
    font-family: 'Space Grotesk', 'Inter', sans-serif !important;
    letter-spacing: -0.01em !important;
    color: var(--text-0) !important;
}
.stApp h1 {
    font-weight: 800 !important;
    background: linear-gradient(135deg, #FFFFFF 0%, #A5F3FC 50%, #67E8F9 100%);
    -webkit-background-clip: text; background-clip: text;
    color: transparent !important;
    text-shadow: 0 0 30px rgba(103, 232, 249, 0.18);
}
code, kbd, pre, .stCodeBlock {
    font-family: 'JetBrains Mono', monospace !important;
}

/* ═══ Buttons — JARVIS pill style ════════════════════════════════════════ */
.stApp .stButton > button,
.stApp button[kind="primary"],
.stApp button[kind="secondary"],
.stApp [data-testid="stBaseButton-primary"],
.stApp [data-testid="stBaseButton-secondary"] {
    background: linear-gradient(135deg, rgba(20, 28, 48, 0.85), rgba(15, 21, 36, 0.85)) !important;
    border: 1px solid rgba(103, 232, 249, 0.28) !important;
    color: #E2E8F0 !important;
    border-radius: 10px !important;
    font-family: 'JetBrains Mono', monospace !important;
    font-size: 12px !important;
    font-weight: 700 !important;
    letter-spacing: 0.15em !important;
    text-transform: uppercase !important;
    padding: 10px 18px !important;
    transition: all 0.22s cubic-bezier(0.16, 1, 0.3, 1) !important;
    box-shadow: 0 2px 10px rgba(0,0,0,0.3) !important;
}
.stApp .stButton > button:hover,
.stApp [data-testid="stBaseButton-primary"]:hover,
.stApp [data-testid="stBaseButton-secondary"]:hover {
    border-color: #67E8F9 !important;
    color: #FFFFFF !important;
    transform: translateY(-1px) !important;
    box-shadow: 0 6px 22px rgba(0,0,0,0.45), 0 0 24px rgba(103, 232, 249, 0.25) !important;
}
.stApp .stButton > button[kind="primary"],
.stApp [data-testid="stBaseButton-primary"] {
    background: linear-gradient(135deg, #67E8F9 0%, #22D3EE 50%, #3B82F6 100%) !important;
    color: #050810 !important;
    border: none !important;
    box-shadow: 0 4px 18px rgba(103, 232, 249, 0.45) !important;
}
.stApp .stButton > button[kind="primary"]:hover,
.stApp [data-testid="stBaseButton-primary"]:hover {
    box-shadow: 0 8px 28px rgba(103, 232, 249, 0.55), 0 0 40px rgba(103, 232, 249, 0.30) !important;
    color: #050810 !important;
}

/* ═══ Inputs ═════════════════════════════════════════════════════════════ */
.stApp [data-testid="stTextInput"] input,
.stApp [data-testid="stTextArea"] textarea,
.stApp [data-testid="stNumberInput"] input,
.stApp [data-baseweb="input"] input,
.stApp [data-baseweb="textarea"] textarea {
    background: rgba(8, 14, 28, 0.75) !important;
    border: 1px solid rgba(103, 232, 249, 0.22) !important;
    color: #F8FAFC !important;
    border-radius: 10px !important;
    font-family: 'Inter', sans-serif !important;
}
.stApp [data-baseweb="input"]:focus-within,
.stApp [data-baseweb="textarea"]:focus-within {
    border-color: #67E8F9 !important;
    box-shadow: 0 0 0 3px rgba(103, 232, 249, 0.15) !important;
}

/* Selectbox */
.stApp [data-baseweb="select"] > div {
    background: rgba(8, 14, 28, 0.75) !important;
    border: 1px solid rgba(103, 232, 249, 0.22) !important;
    border-radius: 10px !important;
    color: #F8FAFC !important;
}
.stApp [data-baseweb="popover"] [role="listbox"] {
    background: #0B1020 !important;
    border: 1px solid rgba(103, 232, 249, 0.28) !important;
    border-radius: 10px !important;
    box-shadow: 0 22px 60px rgba(0,0,0,0.6), 0 0 30px rgba(103, 232, 249, 0.12) !important;
}
.stApp [data-baseweb="popover"] li:hover { background: rgba(103, 232, 249, 0.08) !important; }
.stApp [data-baseweb="popover"] li[aria-selected="true"] {
    background: linear-gradient(90deg, rgba(103, 232, 249, 0.18), transparent) !important;
    color: #67E8F9 !important;
}

/* Slider */
.stApp [data-baseweb="slider"] [role="slider"] {
    background: linear-gradient(135deg, #67E8F9, #3B82F6) !important;
    border: 2px solid #050810 !important;
    box-shadow: 0 0 0 1px #67E8F9, 0 0 14px rgba(103, 232, 249, 0.6) !important;
}
.stApp [data-baseweb="slider"] [data-testid="stSliderTickBarMin"],
.stApp [data-baseweb="slider"] [data-testid="stSliderTickBarMax"] {
    color: var(--text-2) !important;
    font-family: 'JetBrains Mono', monospace !important;
    font-size: 10px !important;
}

/* File uploader */
.stApp [data-testid="stFileUploader"] section,
.stApp [data-testid="stFileUploaderDropzone"] {
    background: rgba(8, 14, 28, 0.6) !important;
    border: 1px dashed rgba(103, 232, 249, 0.35) !important;
    border-radius: 14px !important;
    transition: all 0.25s ease !important;
}
.stApp [data-testid="stFileUploader"] section:hover,
.stApp [data-testid="stFileUploaderDropzone"]:hover {
    border-color: #67E8F9 !important;
    background: rgba(103, 232, 249, 0.06) !important;
    box-shadow: 0 0 30px rgba(103, 232, 249, 0.15) !important;
}

/* Checkbox / radio */
.stApp [data-baseweb="checkbox"] [data-checked="true"],
.stApp [data-baseweb="radio"] [data-checked="true"] {
    background: linear-gradient(135deg, #67E8F9, #3B82F6) !important;
    border-color: #67E8F9 !important;
}

/* Tabs */
.stApp [data-baseweb="tab-list"] {
    border-bottom: 1px solid rgba(103, 232, 249, 0.18) !important;
    gap: 4px !important;
}
.stApp [data-baseweb="tab"] {
    background: transparent !important;
    color: #94A3B8 !important;
    font-family: 'JetBrains Mono', monospace !important;
    font-size: 11px !important;
    font-weight: 700 !important;
    letter-spacing: 0.2em !important;
    text-transform: uppercase !important;
    padding: 12px 20px !important;
    border-radius: 10px 10px 0 0 !important;
    border: 1px solid transparent !important;
    border-bottom: none !important;
}
.stApp [data-baseweb="tab"]:hover { color: #67E8F9 !important; }
.stApp [data-baseweb="tab"][aria-selected="true"] {
    color: #67E8F9 !important;
    background: linear-gradient(180deg, rgba(103, 232, 249, 0.12), rgba(103, 232, 249, 0.02)) !important;
    border-color: rgba(103, 232, 249, 0.3) !important;
}
.stApp [data-baseweb="tab-highlight"] {
    background: linear-gradient(90deg, #67E8F9, #3B82F6) !important;
    height: 3px !important;
    box-shadow: 0 0 12px rgba(103, 232, 249, 0.6) !important;
}

/* Expander */
.stApp [data-testid="stExpander"] {
    background: rgba(20, 28, 48, 0.5) !important;
    border: 1px solid rgba(103, 232, 249, 0.18) !important;
    border-radius: 12px !important;
    overflow: hidden !important;
}
.stApp [data-testid="stExpander"] summary {
    color: #E2E8F0 !important;
    font-family: 'JetBrains Mono', monospace !important;
    font-size: 11px !important;
    letter-spacing: 0.15em !important;
    text-transform: uppercase !important;
    font-weight: 700 !important;
}

/* Metrics */
.stApp [data-testid="stMetric"] {
    background: linear-gradient(135deg, rgba(20, 28, 48, 0.6), rgba(10, 16, 30, 0.65)) !important;
    border: 1px solid rgba(103, 232, 249, 0.20) !important;
    border-radius: 14px !important;
    padding: 16px 18px !important;
    position: relative; overflow: hidden;
}
.stApp [data-testid="stMetricValue"] {
    font-family: 'Space Grotesk', sans-serif !important;
    font-weight: 800 !important;
    background: linear-gradient(135deg, #FFFFFF, #67E8F9) !important;
    -webkit-background-clip: text !important; background-clip: text !important;
    color: transparent !important;
}
.stApp [data-testid="stMetricLabel"] {
    font-family: 'JetBrains Mono', monospace !important;
    font-size: 10px !important;
    letter-spacing: 0.3em !important;
    text-transform: uppercase !important;
    color: #67E8F9 !important;
}

/* Progress bar */
.stApp [data-testid="stProgress"] > div > div > div {
    background: linear-gradient(90deg, #67E8F9, #3B82F6) !important;
    box-shadow: 0 0 12px rgba(103, 232, 249, 0.5);
}

/* Alerts */
.stApp [data-testid="stAlert"] {
    background: rgba(20, 28, 48, 0.7) !important;
    border-left: 3px solid #67E8F9 !important;
    border-radius: 10px !important;
}

/* Dividers — subtle cyan gradient */
.stApp hr {
    border: none !important;
    height: 1px !important;
    background: linear-gradient(to right, transparent, rgba(103, 232, 249, 0.4), transparent) !important;
}

/* Code blocks */
.stApp [data-testid="stCodeBlock"] {
    background: rgba(5, 8, 16, 0.85) !important;
    border: 1px solid rgba(103, 232, 249, 0.18) !important;
    border-radius: 10px !important;
}

/* Caption */
.stApp [data-testid="stCaptionContainer"], .stApp [data-testid="stCaption"] {
    color: #7B8AB0 !important;
    font-family: 'JetBrains Mono', monospace !important;
    font-size: 11px !important;
    letter-spacing: 0.08em !important;
}

/* Scrollbar */
::-webkit-scrollbar { width: 10px; height: 10px; }
::-webkit-scrollbar-track { background: rgba(5, 8, 16, 0.4); }
::-webkit-scrollbar-thumb {
    background: linear-gradient(180deg, rgba(103, 232, 249, 0.4), rgba(59, 130, 246, 0.3));
    border-radius: 10px;
    border: 2px solid #050810;
}
::-webkit-scrollbar-thumb:hover { background: linear-gradient(180deg, #67E8F9, #3B82F6); }

/* Selection */
::selection { background: rgba(103, 232, 249, 0.35); color: #FFFFFF; }

/* ═══ HUD primitives — drop into any st.markdown(unsafe_allow_html=True) ═ */
.jv-hud-status {
    display: flex; align-items: center; gap: 12px;
    font-family: 'JetBrains Mono', monospace;
    font-size: 11px; letter-spacing: 0.25em; text-transform: uppercase;
    color: #67E8F9; margin: 4px 0 18px;
}
.jv-hud-pulse {
    width: 8px; height: 8px; border-radius: 50%;
    background: #34D399; box-shadow: 0 0 12px #34D399;
    animation: jvPulse 1.8s ease-in-out infinite;
    position: relative;
}
.jv-hud-pulse::after {
    content: ''; position: absolute; inset: -6px;
    border-radius: 50%; border: 1px solid #34D399;
    animation: jvPulseRing 1.8s ease-out infinite;
}
@keyframes jvPulse { 0%,100% { opacity: 1; transform: scale(1); } 50% { opacity: 0.55; transform: scale(0.88); } }
@keyframes jvPulseRing {
    0% { opacity: 0.9; transform: scale(0.6); }
    100% { opacity: 0; transform: scale(2.4); }
}
.jv-hud-tail {
    flex: 1; height: 1px;
    background: linear-gradient(to right, rgba(103, 232, 249, 0.45), transparent);
}
.jv-hud-meta { color: #7B8AB0; font-size: 10px; letter-spacing: 0.25em; }

.jv-hud-title {
    font-family: 'Space Grotesk', sans-serif;
    font-weight: 800;
    font-size: clamp(28px, 4vw, 44px);
    letter-spacing: -0.02em;
    background: linear-gradient(135deg, #FFFFFF 0%, #A5F3FC 50%, #67E8F9 100%);
    -webkit-background-clip: text; background-clip: text;
    color: transparent;
    margin: 0 0 6px;
    text-shadow: 0 0 30px rgba(103, 232, 249, 0.18);
}
.jv-hud-sub {
    color: #94A3B8;
    font-size: 14px;
    margin: 0 0 22px;
    max-width: 720px;
}
.jv-hud-card {
    background: linear-gradient(135deg, rgba(20, 28, 48, 0.6) 0%, rgba(10, 16, 30, 0.65) 100%);
    border: 1px solid rgba(103, 232, 249, 0.22);
    border-radius: 16px;
    padding: 20px 22px;
    position: relative; overflow: hidden;
    backdrop-filter: blur(14px);
}
.jv-hud-card::before {
    content: ''; position: absolute; top: 0; right: 0;
    width: 120px; height: 120px;
    background: radial-gradient(circle at 100% 0%, rgba(103, 232, 249, 0.18), transparent 60%);
    pointer-events: none;
}
.jv-hud-label {
    font-family: 'JetBrains Mono', monospace;
    font-size: 10px;
    letter-spacing: 0.3em;
    text-transform: uppercase;
    color: #67E8F9;
    margin-bottom: 8px;
    font-weight: 700;
}

/* Crosshair page corners (decorative, drop in HTML) */
.jv-crosshair { position: fixed; width: 14px; height: 14px; border: 1px solid rgba(103, 232, 249, 0.4); pointer-events: none; z-index: 1; }
.jv-crosshair.tl { top: 18px; left: 18px; border-right: none; border-bottom: none; }
.jv-crosshair.tr { top: 18px; right: 18px; border-left: none; border-bottom: none; }
.jv-crosshair.bl { bottom: 18px; left: 18px; border-right: none; border-top: none; }
.jv-crosshair.br { bottom: 18px; right: 18px; border-left: none; border-top: none; }

/* Dialogs */
.stApp [data-testid="stDialog"] > div {
    background: linear-gradient(135deg, rgba(20, 28, 48, 0.92), rgba(10, 16, 30, 0.96)) !important;
    border: 1px solid rgba(103, 232, 249, 0.28) !important;
    box-shadow: 0 28px 80px rgba(0,0,0,0.7), 0 0 60px rgba(103, 232, 249, 0.18) !important;
    backdrop-filter: blur(24px) !important;
}

/* Sidebar */
.stApp [data-testid="stSidebar"], .stApp section[data-testid="stSidebar"] {
    background: linear-gradient(180deg, rgba(11, 16, 32, 0.85) 0%, rgba(5, 8, 16, 0.92) 100%) !important;
    border-right: 1px solid rgba(103, 232, 249, 0.15) !important;
    backdrop-filter: blur(18px) !important;
}

/* Streamlit's top toolbar (deploy / hamburger) hide ─ keep HUD clean */
.stApp header[data-testid="stHeader"] { background: transparent !important; }
.stApp [data-testid="stToolbar"] {
    background: rgba(11, 16, 32, 0.6) !important;
    backdrop-filter: blur(12px);
    border-radius: 0 0 0 14px;
}

/* Spinner — cyan glow */
.stApp [data-testid="stSpinner"] > div > div { border-top-color: #67E8F9 !important; }

</style>
"""


def inject_jarvis_overrides() -> None:
    """Apply the JARVIS theme override layer on top of Studio's existing CSS."""
    st.markdown(_JARVIS_OVERRIDE_CSS, unsafe_allow_html=True)


# ─── HUD HTML helpers ───────────────────────────────────────────────────────

def hud_status_html(label: str, meta: str = "") -> str:
    """Returns HTML for a JARVIS hud-status pulse bar.

    Example:
        st.markdown(hud_status_html("FRONT ARTWORK · IMAGE WORKSPACE", "v4.2"), unsafe_allow_html=True)
    """
    meta_html = f'<span class="jv-hud-meta">{meta}</span>' if meta else ''
    return (
        f'<div class="jv-hud-status">'
        f'<span class="jv-hud-pulse"></span>'
        f'<span>{label}</span>'
        f'<span class="jv-hud-tail"></span>'
        f'{meta_html}'
        f'</div>'
    )


def hud_title_html(title: str, sub: str = "") -> str:
    """Returns HTML for a JARVIS-style page title + subtitle."""
    sub_html = f'<p class="jv-hud-sub">{sub}</p>' if sub else ''
    return f'<h1 class="jv-hud-title">{title}</h1>{sub_html}'


def crosshair_corners_html() -> str:
    """Decorative crosshair corners for the page."""
    return (
        '<span class="jv-crosshair tl"></span>'
        '<span class="jv-crosshair tr"></span>'
        '<span class="jv-crosshair bl"></span>'
        '<span class="jv-crosshair br"></span>'
    )
