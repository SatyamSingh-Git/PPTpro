"""
Deterministic theme generator — one seed colour → a full, accessible palette.

Zero LLM, zero network, infinite variety. The maths runs in OKLCH (perceptually
uniform) so tonal steps look evenly spaced and hue rotations stay balanced, then
text/muted lightness is nudged until it clears WCAG contrast against the
background. Output is a `BrandKit` (palette + fonts + a chart ramp), so it plugs
straight into the existing brand machinery and renders identically through BOTH
renderers (HTML + editable PPTX) and every Magic-Resize format.

Inspired by Presenton's `theme_utils.py`, re-grounded on DeckForge's own tokens
(bg / surface / surface2 / text / muted / primary / secondary / border) and its
existing `contrast_ratio` checker.
"""
from __future__ import annotations

import math
import random

from deckforge.theme import contrast_ratio
from ir import BrandKit, BrandPalette, slugify

# ---- sRGB <-> OKLab/OKLCH (Björn Ottosson's transform) ----------------------
def _srgb_to_lin(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _lin_to_srgb(c: float) -> float:
    c = max(0.0, min(1.0, c))
    return 12.92 * c if c <= 0.0031308 else 1.055 * (c ** (1 / 2.4)) - 0.055


def hex_to_oklch(hexv: str) -> tuple[float, float, float]:
    h = hexv.lstrip("#")
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    r, g, b = (_srgb_to_lin(int(h[i:i + 2], 16) / 255) for i in (0, 2, 4))
    l = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b
    m = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b
    s = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b
    l_, m_, s_ = (max(v, 0.0) ** (1 / 3) for v in (l, m, s))
    L = 0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_
    A = 1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_
    B = 0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_
    C = math.hypot(A, B)
    H = math.degrees(math.atan2(B, A)) % 360
    return L, C, H


def oklch_to_hex(L: float, C: float, H: float) -> str:
    a = C * math.cos(math.radians(H))
    b = C * math.sin(math.radians(H))
    l_ = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m_ = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s_ = (L - 0.0894841775 * a - 1.2914855480 * b) ** 3
    r = _lin_to_srgb(+4.0767416621 * l_ - 3.3077115913 * m_ + 0.2309699292 * s_)
    g = _lin_to_srgb(-1.2684380046 * l_ + 2.6097574011 * m_ - 0.3413193965 * s_)
    bl = _lin_to_srgb(-0.0041960863 * l_ - 0.7034186147 * m_ + 1.7076147010 * s_)
    return "#%02X%02X%02X" % (round(r * 255), round(g * 255), round(bl * 255))


def _ramp_step(L: float, C: float, H: float) -> str:
    """A hue-locked tone, with chroma damped at the light/dark extremes so very
    pale or very deep steps don't look muddy or neon."""
    edge = 1.0 - abs(L - 0.55) / 0.55          # 1 at mid-L, →0 at the extremes
    return oklch_to_hex(L, max(0.0, C * max(edge, 0.0) ** 0.5), H)


def _contrast_tone(target_L: float, C: float, H: float, bg: str, want: float,
                   lighten: bool) -> str:
    """Walk lightness away from the background until `want` contrast is met."""
    L = target_L
    for _ in range(200):
        c = _ramp_step(L, C, H)
        if contrast_ratio(c, bg) >= want:
            return c
        L = min(1.0, L + 0.01) if lighten else max(0.0, L - 0.01)
        if L in (0.0, 1.0):
            c = _ramp_step(L, C, H)
            if contrast_ratio(c, bg) >= want:
                return c
            break
    return "#FFFFFF" if lighten else "#0B0B12"


# ---- palette generation -----------------------------------------------------
_SEC_RULE = {"complement": 180, "analogous": 35, "triadic": 120, "split": 150}


def generate_palette(seed: str, dark: bool = False, secondary: str = "complement",
                     neutral_tint: float = 0.18) -> BrandPalette:
    """One seed colour → a complete, WCAG-safe BrandPalette.

    `neutral_tint` (0..1) pulls the neutrals gently toward the seed hue so the
    deck reads cohesive instead of plain grey. Text clears 7:1 and muted 4.5:1
    against the background — guaranteed, by construction."""
    L0, C0, H = hex_to_oklch(seed)
    sec_h = (H + _SEC_RULE.get(secondary, 180)) % 360
    nC = min(C0, 0.05) * neutral_tint          # faint neutral chroma

    if dark:
        bg = _ramp_step(0.17, nC, H)
        surface = _ramp_step(0.23, nC, H)
        surface2 = _ramp_step(0.28, nC, H)
        border = _ramp_step(0.34, nC, H)
        text = _contrast_tone(0.96, nC * 0.6, H, bg, 7.0, lighten=True)
        muted = _contrast_tone(0.72, nC, H, bg, 4.5, lighten=True)
        primary = _ramp_step(max(0.62, min(L0, 0.78)), max(C0, 0.10), H)
        sec = _ramp_step(max(0.62, min(L0, 0.78)), max(C0, 0.10), sec_h)
    else:
        bg = _ramp_step(0.985, nC * 0.5, H)
        surface = "#FFFFFF"
        surface2 = _ramp_step(0.955, nC, H)
        border = _ramp_step(0.90, nC, H)
        text = _contrast_tone(0.24, min(C0, 0.05), H, bg, 7.0, lighten=False)
        muted = _contrast_tone(0.50, min(C0, 0.06), H, bg, 4.5, lighten=False)
        primary = _ramp_step(max(0.42, min(L0, 0.62)), max(C0, 0.10), H)
        sec = _ramp_step(max(0.42, min(L0, 0.62)), max(C0, 0.10), sec_h)

    return BrandPalette(bg=bg, surface=surface, surface2=surface2, text=text,
                        muted=muted, primary=primary, secondary=sec, border=border,
                        dark=dark)


def chart_ramp(seed: str, n: int = 10, dark: bool = False) -> list[str]:
    """A categorical chart palette: distinguishable hues spread around the wheel
    from the seed, all at one tone so series read as a harmonious family. Auto-
    tuned light/dark so labels stay legible on the slide background."""
    _, C0, H = hex_to_oklch(seed)
    C = max(C0, 0.12)
    L = 0.70 if dark else 0.55
    # golden-angle-ish spread keeps adjacent series visually distinct
    offsets = [0, 180, 90, 270, 45, 225, 135, 315, 22, 202]
    out = [_ramp_step(L, C, (H + offsets[i % len(offsets)]) % 360) for i in range(n)]
    return out


# ---- font moods (Google families; pptx = an Office-safe fallback) -----------
_FONT_MOODS = {
    "modern":   ("Space Grotesk", "Inter",  "Segoe UI Semibold"),
    "clean":    ("Inter",         "Inter",  "Segoe UI Semibold"),
    "elegant":  ("Fraunces",      "Inter",  "Georgia"),
    "editorial":("Playfair Display", "Inter", "Georgia"),
    "playful":  ("Poppins",       "Inter",  "Segoe UI Semibold"),
    "minimal":  ("Manrope",       "Inter",  "Segoe UI Semibold"),
    "bold":     ("Archivo",       "Inter",  "Segoe UI Semibold"),
}


def theme_from_seed(seed: str, name: str = "", dark: bool = False,
                    secondary: str = "complement", font_mood: str = "modern") -> BrandKit:
    """Seed colour (+ options) → a ready-to-attach BrandKit. Attaching it to a
    deck overrides theme_key so every slide renders on the generated palette."""
    pal = generate_palette(seed, dark=dark, secondary=secondary)
    head, body, head_pptx = _FONT_MOODS.get(font_mood, _FONT_MOODS["modern"])
    label = (name or "").strip() or f"Custom {seed.upper()}"
    return BrandKit(name=label[:48], palette=pal, heading_font=head, body_font=body,
                    heading_pptx=head_pptx, body_pptx="Segoe UI",
                    logo_text=label[:24], source_url="")


_SHUFFLE_MOODS = list(_FONT_MOODS.keys())
_SHUFFLE_SECONDARY = list(_SEC_RULE.keys())


def shuffle_theme(dark: bool | None = None, rng: random.Random | None = None) -> BrandKit:
    """A fresh, random-but-tasteful theme — the 'surprise me' / 'shuffle' button.
    Seeds a vivid mid-tone hue, then runs the same accessible generator."""
    r = rng or random
    H = r.uniform(0, 360)
    seed = oklch_to_hex(0.58, r.uniform(0.13, 0.20), H)
    is_dark = r.random() < 0.4 if dark is None else dark
    return theme_from_seed(seed, name="Shuffled", dark=is_dark,
                           secondary=r.choice(_SHUFFLE_SECONDARY),
                           font_mood=r.choice(_SHUFFLE_MOODS))


def palette_preview(pal: BrandPalette) -> dict:
    """Report the WCAG contrast of the key text pairs (for a UI accessibility badge)."""
    return {
        "text_on_bg": contrast_ratio(pal.text, pal.bg),
        "muted_on_bg": contrast_ratio(pal.muted, pal.bg),
        "text_on_surface": contrast_ratio(pal.text, pal.surface),
        "primary_on_bg": contrast_ratio(pal.primary, pal.bg),
    }
