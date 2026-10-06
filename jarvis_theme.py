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
    --hot:        #0A84FF !important;
    --cool:       #64D2FF !important;
    --hot-dim:    rgba(10, 132, 255, 0.22) !important;
    --cool-dim:   rgba(100, 210, 255, 0.22) !important;
    --hot-glow:   rgba(10, 132, 255, 0.55) !important;
    --cool-glow:  rgba(100, 210, 255, 0.55) !important;
    --duo:        linear-gradient(135deg, #64D2FF 0%, #0A84FF 50%, #BF5AF2 100%) !important;
    --duo-soft:   linear-gradient(135deg, rgba(100, 210, 255,.18) 0%, rgba(10, 132, 255,.18) 100%) !important;

    /* Surface stack — JARVIS midnight navy */
    --base-0:     #16161A !important;
    --base-1:     #1D1D1F !important;
    --base-2:     #262629 !important;
    --base-3:     #323236 !important;

    /* Glass cards */
    --glass-tint:    rgba(38, 38, 41, 0.60) !important;
    --glass-border:  rgba(10, 132, 255, 0.18) !important;
    --glass-edge:    linear-gradient(135deg,
                       rgba(100, 210, 255,0.28) 0%,
                       rgba(167,139,250,0.10) 50%,
                       rgba(10, 132, 255,0.28) 100%) !important;
    --glass-shadow:  0 22px 70px -12px rgba(0, 0, 0, 0.75),
                     0 0 0 1px rgba(10, 132, 255, 0.10),
                     0 2px 0 inset rgba(255, 255, 255, 0.04) !important;

    /* Text — cool slate hierarchy */
    --text-0:     #F5F5F7 !important;
    --text-1:     #A1A1A6 !important;
    --text-2:     #6E6E73 !important;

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
    --pt-border-strong: rgba(10, 132, 255,0.28) !important;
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
        radial-gradient(ellipse at 18% 8%, rgba(10, 132, 255, 0.10) 0%, transparent 45%),
        radial-gradient(ellipse at 82% 92%, rgba(167, 139, 250, 0.08) 0%, transparent 45%),
        radial-gradient(ellipse at 50% 60%, rgba(191, 90, 242, 0.06) 0%, transparent 55%),
        linear-gradient(180deg, #16161A 0%, #1D1D1F 50%, #16161A 100%) fixed !important;
    background-color: #16161A !important;
}

/* Subtle grid overlay */
html body [data-testid="stAppViewContainer"]::before {
    content: '';
    position: fixed; inset: 0;
    background-image:
        linear-gradient(rgba(10, 132, 255, 0.025) 1px, transparent 1px),
        linear-gradient(90deg, rgba(10, 132, 255, 0.025) 1px, transparent 1px);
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
    background: linear-gradient(135deg, #F5F5F7 0%, #64D2FF 50%, #0A84FF 100%);
    -webkit-background-clip: text; background-clip: text;
    color: transparent !important;
    text-shadow: 0 0 30px rgba(10, 132, 255, 0.18);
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
    background: linear-gradient(135deg, rgba(38, 38, 41, 0.85), rgba(29, 29, 31, 0.85)) !important;
    border: 1px solid rgba(10, 132, 255, 0.28) !important;
    color: #F5F5F7 !important;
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
    border-color: #0A84FF !important;
    color: #F5F5F7 !important;
    transform: translateY(-1px) !important;
    box-shadow: 0 6px 22px rgba(0,0,0,0.45), 0 0 24px rgba(10, 132, 255, 0.25) !important;
}
.stApp .stButton > button[kind="primary"],
.stApp [data-testid="stBaseButton-primary"] {
    background: linear-gradient(135deg, #0A84FF 0%, #5E5CE6 50%, #BF5AF2 100%) !important;
    color: #16161A !important;
    border: none !important;
    box-shadow: 0 4px 18px rgba(10, 132, 255, 0.45) !important;
}
.stApp .stButton > button[kind="primary"]:hover,
.stApp [data-testid="stBaseButton-primary"]:hover {
    box-shadow: 0 8px 28px rgba(10, 132, 255, 0.55), 0 0 40px rgba(10, 132, 255, 0.30) !important;
    color: #16161A !important;
}

/* ═══ Inputs ═════════════════════════════════════════════════════════════ */
.stApp [data-testid="stTextInput"] input,
.stApp [data-testid="stTextArea"] textarea,
.stApp [data-testid="stNumberInput"] input,
.stApp [data-baseweb="input"] input,
.stApp [data-baseweb="textarea"] textarea {
    background: rgba(8, 14, 28, 0.75) !important;
    border: 1px solid rgba(10, 132, 255, 0.22) !important;
    color: #F5F5F7 !important;
    border-radius: 10px !important;
    font-family: 'Inter', sans-serif !important;
}
.stApp [data-baseweb="input"]:focus-within,
.stApp [data-baseweb="textarea"]:focus-within {
    border-color: #0A84FF !important;
    box-shadow: 0 0 0 3px rgba(10, 132, 255, 0.15) !important;
}

/* Selectbox */
.stApp [data-baseweb="select"] > div {
    background: rgba(8, 14, 28, 0.75) !important;
    border: 1px solid rgba(10, 132, 255, 0.22) !important;
    border-radius: 10px !important;
    color: #F5F5F7 !important;
}
.stApp [data-baseweb="popover"] [role="listbox"] {
    background: #1D1D1F !important;
    border: 1px solid rgba(10, 132, 255, 0.28) !important;
    border-radius: 10px !important;
    box-shadow: 0 22px 60px rgba(0,0,0,0.6), 0 0 30px rgba(10, 132, 255, 0.12) !important;
}
.stApp [data-baseweb="popover"] li:hover { background: rgba(10, 132, 255, 0.08) !important; }
.stApp [data-baseweb="popover"] li[aria-selected="true"] {
    background: linear-gradient(90deg, rgba(10, 132, 255, 0.18), transparent) !important;
    color: #0A84FF !important;
}

/* Slider */
.stApp [data-baseweb="slider"] [role="slider"] {
    background: linear-gradient(135deg, #0A84FF, #BF5AF2) !important;
    border: 2px solid #16161A !important;
    box-shadow: 0 0 0 1px #0A84FF, 0 0 14px rgba(10, 132, 255, 0.6) !important;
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
    border: 1px dashed rgba(10, 132, 255, 0.35) !important;
    border-radius: 14px !important;
    transition: all 0.25s ease !important;
}
.stApp [data-testid="stFileUploader"] section:hover,
.stApp [data-testid="stFileUploaderDropzone"]:hover {
    border-color: #0A84FF !important;
    background: rgba(10, 132, 255, 0.06) !important;
    box-shadow: 0 0 30px rgba(10, 132, 255, 0.15) !important;
}

/* Checkbox / radio */
.stApp [data-baseweb="checkbox"] [data-checked="true"],
.stApp [data-baseweb="radio"] [data-checked="true"] {
    background: linear-gradient(135deg, #0A84FF, #BF5AF2) !important;
    border-color: #0A84FF !important;
}

/* Tabs */
.stApp [data-baseweb="tab-list"] {
    border-bottom: 1px solid rgba(10, 132, 255, 0.18) !important;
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
.stApp [data-baseweb="tab"]:hover { color: #0A84FF !important; }
.stApp [data-baseweb="tab"][aria-selected="true"] {
    color: #0A84FF !important;
    background: linear-gradient(180deg, rgba(10, 132, 255, 0.12), rgba(10, 132, 255, 0.02)) !important;
    border-color: rgba(10, 132, 255, 0.3) !important;
}
.stApp [data-baseweb="tab-highlight"] {
    background: linear-gradient(90deg, #0A84FF, #BF5AF2) !important;
    height: 3px !important;
    box-shadow: 0 0 12px rgba(10, 132, 255, 0.6) !important;
}

/* Expander */
.stApp [data-testid="stExpander"] {
    background: rgba(38, 38, 41, 0.5) !important;
    border: 1px solid rgba(10, 132, 255, 0.18) !important;
    border-radius: 12px !important;
    overflow: hidden !important;
}
.stApp [data-testid="stExpander"] summary {
    color: #F5F5F7 !important;
    font-family: 'JetBrains Mono', monospace !important;
    font-size: 11px !important;
    letter-spacing: 0.15em !important;
    text-transform: uppercase !important;
    font-weight: 700 !important;
}

/* Metrics */
.stApp [data-testid="stMetric"] {
    background: linear-gradient(135deg, rgba(38, 38, 41, 0.6), rgba(10, 16, 30, 0.65)) !important;
    border: 1px solid rgba(10, 132, 255, 0.20) !important;
    border-radius: 14px !important;
    padding: 16px 18px !important;
    position: relative; overflow: hidden;
}
.stApp [data-testid="stMetricValue"] {
    font-family: 'Space Grotesk', sans-serif !important;
    font-weight: 800 !important;
    background: linear-gradient(135deg, #F5F5F7, #0A84FF) !important;
    -webkit-background-clip: text !important; background-clip: text !important;
    color: transparent !important;
}
.stApp [data-testid="stMetricLabel"] {
    font-family: 'JetBrains Mono', monospace !important;
    font-size: 10px !important;
    letter-spacing: 0.3em !important;
    text-transform: uppercase !important;
    color: #0A84FF !important;
}

/* Progress bar */
.stApp [data-testid="stProgress"] > div > div > div {
    background: linear-gradient(90deg, #0A84FF, #BF5AF2) !important;
    box-shadow: 0 0 12px rgba(10, 132, 255, 0.5);
}

/* Alerts */
.stApp [data-testid="stAlert"] {
    background: rgba(38, 38, 41, 0.7) !important;
    border-left: 3px solid #0A84FF !important;
    border-radius: 10px !important;
}

/* Dividers — subtle cyan gradient */
.stApp hr {
    border: none !important;
    height: 1px !important;
    background: linear-gradient(to right, transparent, rgba(10, 132, 255, 0.4), transparent) !important;
}

/* Code blocks */
.stApp [data-testid="stCodeBlock"] {
    background: rgba(5, 8, 16, 0.85) !important;
    border: 1px solid rgba(10, 132, 255, 0.18) !important;
    border-radius: 10px !important;
}

/* Caption */
.stApp [data-testid="stCaptionContainer"], .stApp [data-testid="stCaption"] {
    color: #6E6E73 !important;
    font-family: 'JetBrains Mono', monospace !important;
    font-size: 11px !important;
    letter-spacing: 0.08em !important;
}

/* Scrollbar */
::-webkit-scrollbar { width: 10px; height: 10px; }
::-webkit-scrollbar-track { background: rgba(5, 8, 16, 0.4); }
::-webkit-scrollbar-thumb {
    background: linear-gradient(180deg, rgba(10, 132, 255, 0.4), rgba(191, 90, 242, 0.3));
    border-radius: 10px;
    border: 2px solid #16161A;
}
::-webkit-scrollbar-thumb:hover { background: linear-gradient(180deg, #0A84FF, #BF5AF2); }

/* Selection */
::selection { background: rgba(10, 132, 255, 0.35); color: #F5F5F7; }

/* ═══ HUD primitives — drop into any st.markdown(unsafe_allow_html=True) ═ */
.jv-hud-status {
    display: flex; align-items: center; gap: 12px;
    font-family: 'JetBrains Mono', monospace;
    font-size: 11px; letter-spacing: 0.25em; text-transform: uppercase;
    color: #0A84FF; margin: 4px 0 18px;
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
    background: linear-gradient(to right, rgba(10, 132, 255, 0.45), transparent);
}
.jv-hud-meta { color: #6E6E73; font-size: 10px; letter-spacing: 0.25em; }

.jv-hud-title {
    font-family: 'Space Grotesk', sans-serif;
    font-weight: 800;
    font-size: clamp(28px, 4vw, 44px);
    letter-spacing: -0.02em;
    background: linear-gradient(135deg, #F5F5F7 0%, #64D2FF 50%, #0A84FF 100%);
    -webkit-background-clip: text; background-clip: text;
    color: transparent;
    margin: 0 0 6px;
    text-shadow: 0 0 30px rgba(10, 132, 255, 0.18);
}
.jv-hud-sub {
    color: #94A3B8;
    font-size: 14px;
    margin: 0 0 22px;
    max-width: 720px;
}
.jv-hud-card {
    background: linear-gradient(135deg, rgba(38, 38, 41, 0.6) 0%, rgba(10, 16, 30, 0.65) 100%);
    border: 1px solid rgba(10, 132, 255, 0.22);
    border-radius: 16px;
    padding: 20px 22px;
    position: relative; overflow: hidden;
    backdrop-filter: blur(14px);
}
.jv-hud-card::before {
    content: ''; position: absolute; top: 0; right: 0;
    width: 120px; height: 120px;
    background: radial-gradient(circle at 100% 0%, rgba(10, 132, 255, 0.18), transparent 60%);
    pointer-events: none;
}
.jv-hud-label {
    font-family: 'JetBrains Mono', monospace;
    font-size: 10px;
    letter-spacing: 0.3em;
    text-transform: uppercase;
    color: #0A84FF;
    margin-bottom: 8px;
    font-weight: 700;
}

/* Crosshair page corners (decorative, drop in HTML) */
.jv-crosshair { position: fixed; width: 14px; height: 14px; border: 1px solid rgba(10, 132, 255, 0.4); pointer-events: none; z-index: 1; }
.jv-crosshair.tl { top: 18px; left: 18px; border-right: none; border-bottom: none; }
.jv-crosshair.tr { top: 18px; right: 18px; border-left: none; border-bottom: none; }
.jv-crosshair.bl { bottom: 18px; left: 18px; border-right: none; border-top: none; }
.jv-crosshair.br { bottom: 18px; right: 18px; border-left: none; border-top: none; }

/* Dialogs */
.stApp [data-testid="stDialog"] > div {
    background: linear-gradient(135deg, rgba(38, 38, 41, 0.92), rgba(10, 16, 30, 0.96)) !important;
    border: 1px solid rgba(10, 132, 255, 0.28) !important;
    box-shadow: 0 28px 80px rgba(0,0,0,0.7), 0 0 60px rgba(10, 132, 255, 0.18) !important;
    backdrop-filter: blur(24px) !important;
}

/* Sidebar */
.stApp [data-testid="stSidebar"], .stApp section[data-testid="stSidebar"] {
    background: linear-gradient(180deg, rgba(29, 29, 31, 0.85) 0%, rgba(5, 8, 16, 0.92) 100%) !important;
    border-right: 1px solid rgba(10, 132, 255, 0.15) !important;
    backdrop-filter: blur(18px) !important;
}

/* Streamlit's top toolbar (deploy / hamburger) hide ─ keep HUD clean */
.stApp header[data-testid="stHeader"] { background: transparent !important; }
.stApp [data-testid="stToolbar"] {
    background: rgba(29, 29, 31, 0.6) !important;
    backdrop-filter: blur(12px);
    border-radius: 0 0 0 14px;
}

/* Spinner — cyan glow */
.stApp [data-testid="stSpinner"] > div > div { border-top-color: #0A84FF !important; }

</style>

<style id="hf-skin">
/* ════════════════════════════════════════════════════════════════════
   VIZUALIZE — "HF" SKIN  ·  purely cosmetic layer
   Loaded last so it wins the cascade over both the app.py design
   system and the jarvis override block above.
   Re-points design tokens only — no selectors that carry behaviour.
   Accent lives in ONE place: --hot / --cool below.
   ════════════════════════════════════════════════════════════════════ */

html, body, .stApp, [data-testid="stAppViewContainer"], :root {
    /* ── Accent ─ acid lime on black ─────────────────────────── */
    --hot:        #0A84FF !important;
    --cool:       #64D2FF !important;
    --hot-dim:    rgba(10, 132, 255, 0.13) !important;
    --cool-dim:   rgba(100, 210, 255, 0.13) !important;
    --hot-glow:   rgba(10, 132, 255, 0.40) !important;
    --cool-glow:  rgba(100, 210, 255, 0.34) !important;
    --duo:        linear-gradient(135deg, #64D2FF 0%, #0A84FF 55%, #BF5AF2 100%) !important;
    --duo-soft:   linear-gradient(135deg, rgba(100, 210, 255,.10) 0%, rgba(10, 132, 255,.10) 100%) !important;

    /* ── Surfaces ─ true black stack, zero hue ───────────────── */
    --base-0:     #16161A !important;
    --base-1:     #1D1D1F !important;
    --base-2:     #262629 !important;
    --base-3:     #323236 !important;
    --bg-4:       #3A3A3E !important;

    /* ── Glass ─ neutral smoke, hairline edge ────────────────── */
    --glass-tint:    rgba(29, 29, 31, 0.80) !important;
    --glass-border:  rgba(255, 255, 255, 0.11) !important;
    --glass-edge:    linear-gradient(135deg,
                       rgba(255,255,255,0.10) 0%,
                       rgba(255,255,255,0.03) 50%,
                       rgba(10, 132, 255,0.14) 100%) !important;
    --glass-shadow:  0 16px 44px -18px rgba(0,0,0,0.55),
                     0 0 0 1px rgba(255,255,255,0.07),
                     0 1px 0 inset rgba(255,255,255,0.07) !important;

    /* ── Text ─ neutral ramp, no blue cast ───────────────────── */
    --text-0:     #F5F5F7 !important;
    --text-1:     #A1A1A6 !important;
    --text-2:     #6E6E73 !important;

    /* ── Status ─ desaturated to sit under the lime ──────────── */
    --danger:     #FF6B6B !important;
    --warn:       #FFC44D !important;
    --success:    #B8F04A !important;

    /* ── Radius ─ softer, more product-like ──────────────────── */
    --r-sm: 10px !important; --r-md: 14px !important;
    --r-lg: 18px !important; --r-xl: 24px !important;

    /* ── Lines ───────────────────────────────────────────────── */
    --line-1: rgba(255,255,255,0.10) !important;
    --line-2: rgba(255,255,255,0.10) !important;
    --line-3: rgba(255,255,255,0.16) !important;

    /* ── Alias re-bind so every downstream --pt-* follows ────── */
    --pt-bg-0: var(--base-0) !important; --pt-bg-1: var(--base-1) !important;
    --pt-bg-2: var(--base-2) !important; --pt-bg-3: var(--base-3) !important;
    --pt-panel: var(--glass-tint) !important; --pt-panel-strong: var(--base-2) !important;
    --pt-glass: var(--glass-tint) !important; --pt-glass-strong: var(--base-2) !important;
    --pt-border: var(--glass-border) !important;
    --pt-border-strong: rgba(255,255,255,0.12) !important;
    --pt-border-glow: var(--hot-glow) !important;
    --pt-accent: var(--hot) !important; --pt-accent-2: var(--cool) !important;
    --pt-accent-glass: var(--hot-dim) !important; --pt-pink-glass: var(--hot-dim) !important;
    --pt-gold: var(--hot) !important; --pt-gold-light: var(--cool) !important;
    --pt-focus-ring: 0 0 0 3px var(--hot-dim) !important;
    --pt-r-sm: var(--r-sm) !important; --pt-r-md: var(--r-md) !important;
    --pt-r-lg: var(--r-lg) !important; --pt-r-xl: var(--r-xl) !important;
    --pt-r-2xl: var(--r-xl) !important;
    --accent: var(--hot) !important; --accent-lit: var(--cool) !important;
    --accent-dim: var(--hot-dim) !important; --accent-glow: var(--hot-glow) !important;
}

/* ── Canvas ─ flat black, kill the HUD grid ──────────────────── */
html body, html body .stApp,
html body [data-testid="stAppViewContainer"] { background: #000 !important; }

html body [data-testid="stAppViewContainer"]::before {
    background:
      radial-gradient(1200px 620px at 22% -10%, rgba(191, 90, 242, 0.10) 0%, transparent 58%),
      radial-gradient(1000px 560px at 72% -6%,  rgba(10, 132, 255, 0.11) 0%, transparent 58%),
      radial-gradient(900px 520px at 92% 104%,  rgba(100, 210, 255, 0.07) 0%, transparent 60%),
      radial-gradient(800px 460px at 8% 96%,    rgba(94, 92, 230, 0.06) 0%, transparent 60%),
      #16161A !important;
    opacity: 1 !important;
}
html body [data-testid="stAppViewContainer"]::after { opacity: 0 !important; }

/* ── Type ─ tighter, more confident ──────────────────────────── */
html body, html body * { font-family: 'Inter', system-ui, sans-serif !important; }
/* That !important also beats Streamlit's Material Symbols font, so every
   icon ligature renders as its literal name ("upload", "close",
   "expand_more"). Icons opt back out — the attribute selector outweighs
   the universal one. */
html body [data-testid^="stIconMaterial"],
html body span.material-symbols-rounded,
html body span.material-symbols-outlined,
html body span.material-icons {
    font-family: 'Material Symbols Rounded', 'Material Symbols Outlined',
                 'Material Icons' !important;
    letter-spacing: normal !important;
    text-transform: none !important;
}
.stApp h1, .stApp h2, .stApp h3, .stApp h4 {
    color: #fff !important;
    letter-spacing: -0.028em !important;
    font-weight: 680 !important;
}
.stApp h1 { font-size: clamp(1.7rem, 2.4vw, 2.5rem) !important; line-height: 1.06 !important; }
.stApp h2 { letter-spacing: -0.024em !important; }
.stApp [data-testid="stCaptionContainer"],
.stApp [data-testid="stCaption"] {
    color: var(--text-2) !important;
    letter-spacing: 0.01em !important;
}

/* ── Buttons ─ lime pill primary, ghost secondary ────────────── */
html body .stApp .stButton > button[kind="primary"],
html body .stApp [data-testid="stBaseButton-primary"] {
    background: var(--hot) !important;
    color: #FFFFFF !important;
    border: none !important;
    border-radius: 999px !important;
    font-weight: 650 !important;
    letter-spacing: -0.006em !important;
    box-shadow: 0 6px 22px -8px rgba(10, 132, 255,0.55) !important;
    transition: transform 160ms cubic-bezier(.22,1,.36,1),
                box-shadow 160ms ease, filter 160ms ease !important;
}
html body .stApp [data-testid="stBaseButton-primary"]:hover {
    filter: brightness(1.07) !important;
    transform: translateY(-1px) !important;
    box-shadow: 0 12px 30px -10px rgba(10, 132, 255,0.68) !important;
}
html body .stApp [data-testid="stBaseButton-primary"]:active { transform: translateY(0) !important; }

html body .stApp .stButton > button,
html body .stApp [data-testid="stBaseButton-secondary"] {
    background: rgba(255,255,255,0.035) !important;
    color: #F5F5F7 !important;
    border: 1px solid rgba(255,255,255,0.10) !important;
    border-radius: 999px !important;
    font-weight: 560 !important;
    transition: background 160ms ease, border-color 160ms ease, transform 160ms ease !important;
}
html body .stApp .stButton > button:hover,
html body .stApp [data-testid="stBaseButton-secondary"]:hover {
    background: rgba(255,255,255,0.075) !important;
    border-color: rgba(255,255,255,0.20) !important;
    color: #fff !important;
    transform: translateY(-1px) !important;
}

/* ── Inputs ─ recessed slate, lime focus ─────────────────────── */
html body .stApp [data-baseweb="select"] > div,
.stApp [data-baseweb="textarea"] textarea,
.stApp [data-baseweb="input"] input {
    background: #242427 !important;
    border: 1px solid rgba(255,255,255,0.09) !important;
    border-radius: var(--r-md) !important;
    color: #F5F5F7 !important;
}
.stApp [data-baseweb="select"] > div:hover,
.stApp [data-baseweb="input"]:hover input { border-color: rgba(255,255,255,0.18) !important; }
.stApp [data-baseweb="textarea"]:focus-within,
.stApp [data-baseweb="select"] > div:focus-within {
    border-color: rgba(10, 132, 255,0.55) !important;
    box-shadow: 0 0 0 3px rgba(10, 132, 255,0.11) !important;
}
.stApp [data-baseweb="popover"] [role="listbox"] {
    background: #232326 !important;
    border: 1px solid rgba(255,255,255,0.10) !important;
    border-radius: var(--r-md) !important;
    box-shadow: 0 24px 60px -16px rgba(0,0,0,0.92) !important;
}
.stApp [data-baseweb="popover"] li:hover { background: rgba(255,255,255,0.06) !important; }
.stApp [data-baseweb="popover"] li[aria-selected="true"] {
    background: var(--hot-dim) !important; color: var(--hot) !important;
}

/* ── Tabs ─ segmented pill ───────────────────────────────────── */
html body .stApp [data-baseweb="tab-list"] {
    background: rgba(255,255,255,0.035) !important;
    border: 1px solid rgba(255,255,255,0.07) !important;
    /* Rounded rect, not a capsule — matches a real segmented control and
       survives wrapping. */
    border-radius: 12px !important;
    padding: 4px !important;
    gap: 2px !important;
    /* Streamlit ships overflow-x:scroll here, so a strip too wide for a
       narrow column renders as clipped half-words with no scroll
       affordance (the "NT | GALLER" bug). Wrap instead. */
    flex-wrap: wrap !important;
    overflow-x: visible !important;
    row-gap: 2px !important;
}
html body .stApp [data-baseweb="tab"] {
    border-radius: 8px !important;
    color: var(--text-1) !important;
    transition: background 160ms ease, color 160ms ease !important;
    /* Was JetBrains Mono 11px uppercase with heavy tracking — needed
       153px of text in a 145px rail. Segmented controls are sentence-case
       system type with no tracking. */
    font-family: var(--font-sans) !important;
    font-size: 11px !important;
    font-weight: 560 !important;
    letter-spacing: 0 !important;
    text-transform: none !important;
    padding: 6px 10px !important;
    min-width: 0 !important;
    white-space: nowrap !important;
}
.stApp [data-baseweb="tab"]:hover { background: rgba(255,255,255,0.05) !important; color: #fff !important; }
html body .stApp [data-baseweb="tab"][aria-selected="true"] {
    background: var(--hot) !important;
    color: #FFFFFF !important;
    font-weight: 660 !important;
}
.stApp [data-baseweb="tab-highlight"] { opacity: 0 !important; }

/* ── Panels / cards ──────────────────────────────────────────── */
html body .stApp [data-testid="stExpander"] {
    background: rgba(29, 29, 31,0.80) !important;
    border: 1px solid rgba(255,255,255,0.07) !important;
    border-radius: var(--r-lg) !important;
    overflow: hidden !important;
}
.stApp [data-testid="stExpander"] summary { color: #F5F5F7 !important; font-weight: 570 !important; }
.stApp [data-testid="stExpander"] summary:hover { background: rgba(255,255,255,0.035) !important; }
html body .stApp [data-testid="stAlert"] {
    background: rgba(255,255,255,0.045) !important;
    border: 1px solid rgba(255,255,255,0.09) !important;
    border-radius: var(--r-md) !important;
    color: #D6D6DB !important;
}
.stApp [data-testid="stMetric"] {
    background: rgba(255,255,255,0.035) !important;
    border: 1px solid rgba(255,255,255,0.07) !important;
    border-radius: var(--r-lg) !important;
}
.stApp [data-testid="stMetricValue"] {
    color: #fff !important; letter-spacing: -0.03em !important; font-weight: 680 !important;
}
.stApp [data-testid="stMetricLabel"] {
    color: var(--text-2) !important; text-transform: uppercase !important;
    letter-spacing: 0.10em !important; font-size: 0.68rem !important;
}
.stApp hr { border-color: rgba(255,255,255,0.07) !important; }

/* ── Uploader ────────────────────────────────────────────────── */
html body .stApp [data-testid="stFileUploaderDropzone"] {
    background: rgba(255,255,255,0.028) !important;
    border: 1px dashed rgba(255,255,255,0.16) !important;
    border-radius: var(--r-lg) !important;
}
.stApp [data-testid="stFileUploaderDropzone"]:hover {
    border-color: rgba(10, 132, 255,0.45) !important;
    background: rgba(10, 132, 255,0.05) !important;
}

/* ── Sliders / progress / spinner ────────────────────────────── */
.stApp [data-baseweb="slider"] [role="slider"] {
    background: var(--hot) !important;
    box-shadow: 0 0 0 4px rgba(10, 132, 255,0.16) !important;
}
.stApp [data-testid="stProgress"] > div > div > div {
    background: linear-gradient(90deg, #BF5AF2, #0A84FF) !important;
}
.stApp [data-testid="stSpinner"] > div > div { border-top-color: #0A84FF !important; }

/* ── Radio / toggle ──────────────────────────────────────────── */
.stApp [data-baseweb="radio"] [data-checked="true"] {
    background: var(--hot) !important; border-color: var(--hot) !important;
}

/* ── Chrome ──────────────────────────────────────────────────── */
.stApp header[data-testid="stHeader"] { background: transparent !important; }
.stApp [data-testid="stSidebar"],
.stApp section[data-testid="stSidebar"] {
    background: #1A1A1D !important;
    border-right: 1px solid rgba(255,255,255,0.06) !important;
}
.stApp [data-testid="stDialog"] > div {
    background: #1D1D1F !important;
    border: 1px solid rgba(255,255,255,0.10) !important;
    border-radius: var(--r-xl) !important;
    box-shadow: 0 40px 110px -30px rgba(0,0,0,0.95) !important;
}
code, kbd, pre, .stCodeBlock, .stApp [data-testid="stCodeBlock"] {
    background: #232326 !important;
    border: 1px solid rgba(255,255,255,0.07) !important;
    border-radius: var(--r-sm) !important;
    color: #D6D6DB !important;
}

/* ── Scrollbar ─ thin + neutral ──────────────────────────────── */
::-webkit-scrollbar { width: 9px !important; height: 9px !important; }
::-webkit-scrollbar-track { background: transparent !important; }
::-webkit-scrollbar-thumb {
    background: rgba(255,255,255,0.13) !important;
    border-radius: 999px !important;
    border: 2px solid transparent !important;
    background-clip: content-box !important;
}
::-webkit-scrollbar-thumb:hover { background: rgba(255,255,255,0.26) !important; background-clip: content-box !important; }
::selection { background: rgba(10, 132, 255,0.28) !important; color: #fff !important; }

/* ── Alerts ─ kill Streamlit's semantic blue ─────────────────── */
html body .stApp [data-testid="stAlertContainer"],
html body .stApp [data-testid="stNotification"] {
    background: rgba(255,255,255,0.045) !important;
    border: 1px solid rgba(255,255,255,0.09) !important;
    border-radius: var(--r-md) !important;
    box-shadow: none !important;
}
html body .stApp [data-testid="stAlertContainer"] * { color: #D6D6DB !important; }

/* ── Button type ─ sentence case, tighter tracking, fits rails ── */
html body .stApp .stButton > button,
html body .stApp [data-testid="stBaseButton-secondary"],
html body .stApp [data-testid="stBaseButton-primary"] {
    font-family: 'Inter', system-ui, sans-serif !important;
    text-transform: none !important;
    letter-spacing: -0.005em !important;
    font-size: 13px !important;
    padding: 9px 16px !important;
    line-height: 1.15 !important;
}

/* ── Final stragglers ─ literal-coloured active states in app.py ─ */
html body .stApp a.pt-nav-btn.pt-nav-active,
html body .stApp a.pt-pt-btn.pt-pt-active,
html body .stApp a.pt-ws-btn.pt-ws-ar-hero,
html body .stApp a.pt-ws-btn.pt-ws-active {
    border-color: rgba(10, 132, 255, 0.40) !important;
}
html body .stApp [data-testid="stTextAreaRootElement"] {
    border-color: rgba(255,255,255,0.09) !important;
    box-shadow: none !important;
}
html body .stApp [data-testid="stTextAreaRootElement"]:focus-within {
    border-color: rgba(10, 132, 255,0.55) !important;
    box-shadow: 0 0 0 3px rgba(10, 132, 255,0.11) !important;
}

/* ── HUD helpers re-tinted to lime ───────────────────────────── */
.jv-hud-title { color: #fff !important; letter-spacing: -0.03em !important; }
.jv-hud-sub, .jv-hud-meta { color: var(--text-2) !important; }
.jv-hud-pulse { background: var(--hot) !important; }
.jv-hud-status { border-color: rgba(255,255,255,0.08) !important; }
.jv-crosshair { border-color: rgba(10, 132, 255,0.42) !important; }
.jv-hud-card {
    background: rgba(29, 29, 31,0.80) !important;
    border: 1px solid rgba(255,255,255,0.07) !important;
    border-radius: var(--r-lg) !important;
}
.jv-hud-label {
    color: var(--text-2) !important;
    text-transform: uppercase !important; letter-spacing: 0.12em !important;
}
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
