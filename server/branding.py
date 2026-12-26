"""
Phase 5 — Brand kits & brand-DNA ingestion (the "your brand" half of trust).

  * build_theme(deck)  — if the deck carries a BrandKit, turn it into the engine's
    Theme so BOTH renderers (HTML + editable PPTX) come out on-brand; otherwise
    fall back to the built-in theme registry.
  * ingest_url(url)    — pull a brand's DNA (accent colours + fonts + wordmark)
    from a public web page. Hard SSRF-guarded (no internal hosts), size/time
    capped, treats fetched content as data only.
  * brand store        — JSON brand kits under server/data/brands (inside e:\\PPT).
  * brand_recolor(deck)— recolour chart series/segments to the brand palette so
    data-viz is on-brand too.

Neutrals (bg/surface/text/border) are anchored to safe light/dark defaults so
contrast/readability is guaranteed; we take the *accent* colours and fonts from
the brand, which is what actually carries identity.
"""
from __future__ import annotations

import base64
import colorsys
import ipaddress
import json
import os
import re
import shutil
import socket
import subprocess
import tempfile
import urllib.request
import uuid
from collections import Counter
from pathlib import Path
from urllib.parse import urljoin, urlparse

from deckforge import get_theme
from deckforge.theme import Fonts, Palette, Theme, contrast_ratio
from ir import BrandKit, BrandPalette, DeckIR, slugify
from store import DATA_DIR

BRANDS_DIR = DATA_DIR / "brands"
BRANDS_DIR.mkdir(parents=True, exist_ok=True)

_LIGHT = dict(bg="#FFFFFF", surface="#F4F6F9", surface2="#E9EDF3", text="#0F172A",
              muted="#5B6677", border="#DCE2EA")
_DARK = dict(bg="#0D1117", surface="#161B22", surface2="#1F262E", text="#E6EDF3",
             muted="#8B949E", border="#283039")
_GENERIC_FONTS = {"sans-serif", "serif", "monospace", "system-ui", "-apple-system",
                  "blinkmacsystemfont", "ui-sans-serif", "ui-serif", "inherit",
                  "arial", "helvetica", "cursive", "fantasy", "ui-monospace"}


# ---- theme construction ----------------------------------------------------
def _hex6(c: str) -> str:
    """Expand #RGB → #RRGGBB so the PPTX renderer's hex_to_rgb never chokes
    (CSS tolerates 3-char hex; OOXML colour parsing does not)."""
    if isinstance(c, str) and c.startswith("#") and len(c) == 4:
        return "#" + "".join(ch * 2 for ch in c[1:])
    return c


def build_theme(deck: DeckIR) -> Theme:
    """Deck → engine Theme. Brand overrides the registry theme when present."""
    if not deck.brand:
        return get_theme(deck.theme_key)
    b = deck.brand
    p = b.palette
    pal = Palette(name=b.name or "Brand", bg=_hex6(p.bg), surface=_hex6(p.surface),
                  surface2=_hex6(p.surface2), text=_hex6(p.text), muted=_hex6(p.muted),
                  primary=_hex6(p.primary), secondary=_hex6(p.secondary),
                  border=_hex6(p.border), dark=p.dark)
    fonts = Fonts(heading_web=b.heading_font or "Inter",
                  body_web=b.body_font or "Inter",
                  heading_pptx=b.heading_pptx or "Segoe UI Semibold",
                  body_pptx=b.body_pptx or "Segoe UI")
    return Theme(key="brand:" + slugify(b.name or "brand"), palette=pal, fonts=fonts,
                 vibrancy=float(getattr(b, "vibrancy", 1.0) or 1.0),
                 glow=float(getattr(b, "glow", 1.0) or 1.0))


# ---- colour helpers --------------------------------------------------------
def _hex_norm(h: str) -> str | None:
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) == 6 and re.fullmatch(r"[0-9a-fA-F]{6}", h):
        return "#" + h.upper()
    return None


def _rgb(h: str):
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _sat_lum(h: str):
    r, g, b = (c / 255 for c in _rgb(h))
    mx, mn = max(r, g, b), min(r, g, b)
    lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
    sat = 0.0 if mx == 0 else (mx - mn) / mx
    return sat, lum


# CSS custom-properties whose name implies a brand colour (weighted highest).
_BRAND_VAR = re.compile(
    r"--[\w-]*(?:brand|accent|primary|button|badge|link|theme)[\w-]*\s*:\s*([^;}\n]+)", re.I)
_TRIPLE = re.compile(r"(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})")


def _rgb_to_hex(r: str, g: str, b: str) -> str | None:
    try:
        r, g, b = int(r), int(g), int(b)
    except ValueError:
        return None
    if max(r, g, b) > 255:
        return None
    return "#%02X%02X%02X" % (r, g, b)


def collect_colors(text: str) -> dict[str, int]:
    """Weighted colour frequency. Modern sites (Shopify, design systems) store
    brand colours as bare `R,G,B` triples inside `--color-*` custom properties,
    so we parse those too and weight brand-named vars far above incidental hex."""
    w: dict[str, int] = {}

    def add(hexv: str | None, weight: int) -> None:
        if hexv:
            w[hexv] = w.get(hexv, 0) + weight

    for m in re.findall(r"#[0-9a-fA-F]{3,6}\b", text):       # plain hex
        add(_hex_norm(m), 1)
    for r, g, b in re.findall(r"rgba?\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})", text):
        add(_rgb_to_hex(r, g, b), 1)                          # rgb()/rgba()
    for val in _BRAND_VAR.findall(text):                     # brand-named vars
        for m in re.findall(r"#[0-9a-fA-F]{3,6}\b", val):
            add(_hex_norm(m), 6)
        for r, g, b in _TRIPLE.findall(val):
            add(_rgb_to_hex(r, g, b), 6)
    for val in re.findall(r"--color-[\w-]*\s*:\s*(\d{1,3}\s*,\s*\d{1,3}\s*,\s*\d{1,3})", text):
        r, g, b = val.split(",")                             # Shopify scheme triples
        add(_rgb_to_hex(r, g, b), 3)
    return w


def _extract_fonts(text: str) -> list[str]:
    fams: list[str] = []
    decls = re.findall(r"font-family\s*:\s*([^;}{]+)", text, re.I)
    decls += re.findall(r"--font-[\w-]*family\s*:\s*([^;}{]+)", text, re.I)  # --font-*-family defs
    for decl in decls:
        for raw in decl.split(","):
            name = raw.strip().strip("'\"").replace("!important", "").strip()
            low = name.lower()
            if (not name or low in _GENERIC_FONTS or "var(" in low
                    or low == "inherit" or low.endswith("-icons")
                    or not (1 < len(name) < 40)):
                continue
            if name not in fams:
                fams.append(name)
    return fams


def derive_palette(weighted: dict[str, int]) -> BrandPalette:
    """Pick accents from weighted colours; anchor neutrals to safe defaults.

    Brand *action* colours tend to be vivid and mid-toned, so rank accents by
    saturation × mid-luminance × source weight — not raw frequency (which is
    dominated by greys and text colours)."""
    accents, dark_neutrals, light_neutrals = [], 0, 0
    for c, wt in weighted.items():
        sat, lum = _sat_lum(c)
        if sat >= 0.25 and 0.05 < lum < 0.95:
            mid = max(1.0 - abs(lum - 0.5) * 1.2, 0.1)
            accents.append((sat * mid * (1 + 0.12 * min(wt, 25)), c))
        elif sat < 0.2:
            if lum < 0.35:
                dark_neutrals += wt
            elif lum > 0.75:
                light_neutrals += wt
    accents.sort(key=lambda sc: -sc[0])
    ranked = [c for _, c in accents]
    dark = dark_neutrals > light_neutrals
    base = dict(_DARK if dark else _LIGHT)
    primary = ranked[0] if ranked else ("#58A6FF" if dark else "#2563EB")
    secondary = ranked[1] if len(ranked) > 1 else ("#3FB950" if dark else "#0EA5E9")
    return BrandPalette(primary=primary, secondary=secondary, dark=dark, **base)


# ---- live theme creator: restyle a brand into a MOOD ----------------------
# Each mood keeps the brand's hue identity but reshapes saturation, light/dark,
# accent relationship and fonts. Fonts are Google families (loaded by the HTML
# engine); pptx_head is an Office-safe fallback for the editable PPTX.
_NEUTRALS = {
    "light":    dict(bg="#FFFFFF", surface="#F4F6F9", surface2="#E9EDF3", text="#0F172A", muted="#5B6677", border="#DCE2EA"),
    "pure":     dict(bg="#FFFFFF", surface="#FAFAFA", surface2="#F2F2F4", text="#111114", muted="#70707A", border="#ECECEF"),
    "cool":     dict(bg="#F8FAFC", surface="#FFFFFF", surface2="#EEF2F7", text="#0F1B2D", muted="#5A6B80", border="#DCE3EC"),
    "warm":     dict(bg="#FFFCF7", surface="#FFFFFF", surface2="#F6EFE6", text="#241B12", muted="#7A6E62", border="#ECE1D4"),
    "dark":     dict(bg="#0D1117", surface="#161B22", surface2="#1F262E", text="#E6EDF3", muted="#8B949E", border="#283039"),
    "deepdark": dict(bg="#08070F", surface="#12111E", surface2="#1B1A2C", text="#F4F5FB", muted="#A1A3B5", border="#262439"),
}
# sat/light are ABSOLUTE targets for the primary (hue is preserved from the brand)
# so restyling is idempotent — re-picking a mood never compounds saturation.
MOODS = {
    "professional": dict(dark=False, sat=0.52, light=0.42, sec="analogous",  neutral="cool",     head="Inter",            body="Inter",   pptx="Segoe UI Semibold", vib=0.7, glow=0.7, tint=0.04),
    "colorful":     dict(dark=False, sat=0.85, light=0.52, sec="complement", neutral="light",    head="Poppins",          body="Inter",   pptx="Segoe UI Semibold", vib=1.9, glow=1.5, tint=0.10),
    "minimal":      dict(dark=False, sat=0.40, light=0.40, sec="mono",       neutral="pure",     head="Inter",            body="Inter",   pptx="Segoe UI Semibold", vib=0.35, glow=0.4, tint=0.0),
    "elegant":      dict(dark=False, sat=0.48, light=0.38, sec="analogous",  neutral="warm",     head="Playfair Display", body="Inter",   pptx="Georgia",           vib=0.75, glow=0.8, tint=0.05),
    "neon":         dict(dark=True,  sat=0.95, light=0.58, sec="complement", neutral="deepdark", head="Space Grotesk",    body="Inter",   pptx="Segoe UI Semibold", vib=2.3, glow=2.1, tint=0.07),
    "bold":         dict(dark=True,  sat=0.82, light=0.52, sec="complement", neutral="dark",     head="Archivo",          body="Inter",   pptx="Segoe UI Semibold", vib=1.8, glow=1.7, tint=0.06),
    "playful":      dict(dark=False, sat=0.88, light=0.56, sec="triadic",    neutral="warm",     head="Baloo 2",          body="Nunito",  pptx="Segoe UI Semibold", vib=1.7, glow=1.4, tint=0.10),
    "funny":        dict(dark=False, sat=0.95, light=0.55, sec="complement", neutral="light",    head="Fredoka",          body="Nunito",  pptx="Segoe UI Semibold", vib=2.0, glow=1.5, tint=0.13),
}


def list_moods() -> list[str]:
    return list(MOODS)


def _clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, x))


def _to_hls(hexv: str):
    r, g, b = (c / 255 for c in _rgb(hexv))
    return colorsys.rgb_to_hls(r, g, b)   # (h, l, s)


def _from_hls(h: float, l: float, s: float) -> str:
    r, g, b = colorsys.hls_to_rgb(h % 1.0, _clamp(l), _clamp(s))
    return "#%02X%02X%02X" % (round(r * 255), round(g * 255), round(b * 255))


def _shift(hexv: str, *, dh: float = 0.0, ds: float = 1.0, dl: float = 0.0) -> str:
    h, l, s = _to_hls(hexv)
    return _from_hls(h + dh / 360.0, l + dl, s * ds)


def style_brand(brand: BrandKit, mood: str) -> BrandKit:
    """Restyle a brand into a mood while preserving its hue identity.
    Hue-preserving + idempotent (absolute sat/light, not multipliers)."""
    spec = MOODS.get(mood, MOODS["professional"])
    h = _to_hls(brand.palette.primary)[0]          # keep ONLY the brand hue
    sat, light = spec["sat"], spec["light"]
    primary = _from_hls(h, light, sat)
    sec_rule = spec["sec"]
    if sec_rule == "complement":
        secondary = _from_hls(h + 0.5, light, sat)
    elif sec_rule == "analogous":
        secondary = _from_hls(h + 30 / 360.0, light, sat)
    elif sec_rule == "triadic":
        secondary = _from_hls(h + 120 / 360.0, light, sat)
    elif sec_rule == "mono":
        secondary = _from_hls(h, _clamp(light + 0.16), sat * 0.75)
    else:
        secondary = brand.palette.secondary
    # cohesive colour wash: pull neutrals a touch toward the brand hue (keeps
    # their lightness/contrast, just adds tone so the deck doesn't read as plain).
    base = dict(_NEUTRALS[spec["neutral"]])
    tint = spec.get("tint", 0.0)
    if tint:
        for key, mult in (("bg", 0.35), ("surface", 0.5), ("surface2", 0.85), ("border", 1.2)):
            bl = _to_hls(base[key])[1]
            base[key] = _from_hls(h, bl, tint * mult)
    pal = BrandPalette(primary=primary, secondary=secondary, dark=spec["dark"], **base)
    label = brand.name.split(" · ")[0]   # don't stack "· neon · neon"
    return BrandKit(name=f"{label} · {mood}", palette=pal,
                    heading_font=spec["head"], body_font=spec["body"],
                    heading_pptx=spec["pptx"], body_pptx="Segoe UI",
                    logo_text=brand.logo_text, source_url=brand.source_url,
                    vibrancy=spec["vib"], glow=spec["glow"])


# ---- SSRF-guarded fetch ----------------------------------------------------
def _assert_public(url: str) -> str:
    p = urlparse(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        raise ValueError("only http(s) URLs are allowed")
    try:
        infos = socket.getaddrinfo(p.hostname, None)
    except socket.gaierror as e:
        raise ValueError(f"cannot resolve host: {e}") from e
    for *_, sockaddr in infos:
        ip = ipaddress.ip_address(sockaddr[0])
        if (ip.is_private or ip.is_loopback or ip.is_link_local
                or ip.is_reserved or ip.is_multicast):
            raise ValueError("host resolves to a non-public address (blocked)")
    return url


def _fetch(url: str, cap: int = 2_000_000) -> str:
    _assert_public(url)
    req = urllib.request.Request(url, headers={"User-Agent": "DeckForge-BrandBot/1.0"})
    with urllib.request.urlopen(req, timeout=12) as r:  # noqa: S310 (guarded above)
        raw = r.read(cap)
    try:
        return raw.decode("utf-8", "replace")
    except Exception:  # noqa: BLE001
        return raw.decode("latin-1", "replace")


# ---- screenshot → pixel palette (the reliable path) ------------------------
_CHROME_CANDIDATES = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]


def _find_browser() -> str | None:
    import os
    for c in _CHROME_CANDIDATES:
        if os.path.exists(c):
            return c
    return None


def _screenshot(url: str) -> Path | None:
    """Render the page headlessly and return a PNG path (or None). SSRF-guarded;
    isolated profile so it never attaches to the user's open Chrome."""
    browser = _find_browser()
    if not browser:
        return None
    _assert_public(url)
    out = Path(tempfile.gettempdir()) / f"df_shot_{uuid.uuid4().hex[:8]}.png"
    profile = Path(tempfile.gettempdir()) / f"df_brand_{uuid.uuid4().hex[:8]}"
    cmd = [browser, "--headless", "--disable-gpu", "--no-sandbox", "--hide-scrollbars",
           "--no-first-run", "--no-default-browser-check", f"--user-data-dir={profile}",
           "--force-device-scale-factor=1", "--window-size=1440,1200",
           "--virtual-time-budget=9000", f"--screenshot={out}", url]
    try:
        subprocess.run(cmd, capture_output=True, timeout=90)
    except Exception:  # noqa: BLE001
        return None
    finally:
        shutil.rmtree(profile, ignore_errors=True)
    return out if out.exists() and out.stat().st_size > 0 else None


def _blend(a: str, b: str, t: float) -> str:
    ra, ga, ba = _rgb(a)
    rb, gb, bb = _rgb(b)
    return "#%02X%02X%02X" % (round(ra + (rb - ra) * t), round(ga + (gb - ga) * t),
                              round(ba + (bb - ba) * t))


def _hue(h: str) -> float:
    r, g, b = (c / 255 for c in _rgb(h))
    return colorsys.rgb_to_hls(r, g, b)[0] * 360


def _norm_hex(c, fallback: str) -> str:
    if isinstance(c, str):
        h = _hex_norm(c.strip())
        if h:
            return h
    return fallback


def _complete_palette(primary: str, secondary: str, bg: str, text: str,
                      dark: bool) -> BrandPalette:
    """Given the four identity colours, derive surface/border/muted and enforce
    a readable text↔bg contrast (so a wrong guess can't make the deck unreadable)."""
    bg = _norm_hex(bg, "#0D1117" if dark else "#FFFFFF")
    # trust the background, not the model's boolean: derive dark from bg luminance
    dark = _sat_lum(bg)[1] < 0.45
    text = _norm_hex(text, "#F4F5FB" if dark else "#0F172A")
    if contrast_ratio(text, bg) < 4.5:
        text = "#F4F5FB" if dark else "#0F172A"
    return BrandPalette(
        bg=bg, text=text,
        surface=_blend(bg, text, 0.05), surface2=_blend(bg, text, 0.10),
        border=_blend(bg, text, 0.16), muted=_blend(text, bg, 0.42),
        primary=_norm_hex(primary, "#58A6FF" if dark else "#2563EB"),
        secondary=_norm_hex(secondary, "#3FB950" if dark else "#0EA5E9"),
        dark=dark)


def palette_from_image(path: Path) -> BrandPalette:
    """Quantise the rendered page (header + hero) into a site-specific palette:
    real neutrals from the dominant background/text, accents ranked by how much
    of the page they cover, weighted by saturation."""
    from PIL import Image

    im = Image.open(path).convert("RGB")
    w, h = im.size
    crop = im.crop((0, 0, w, int(h * 0.55)))   # header + hero is where brand lives
    crop.thumbnail((260, 260))
    q = crop.quantize(colors=24, method=Image.FASTOCTREE).convert("RGB")
    cnt = Counter(q.getdata())
    total = sum(cnt.values()) or 1

    neutrals, accents = [], []
    for rgb, n in cnt.items():
        hexv = "#%02X%02X%02X" % rgb
        sat, lum = _sat_lum(hexv)
        frac = n / total
        # near-black / near-white count as neutrals even if slightly tinted
        if sat < 0.18 or lum < 0.12 or lum > 0.93:
            neutrals.append((frac, lum, hexv))
        elif 0.12 < lum < 0.9:
            accents.append((frac * sat, hexv))  # coverage weighted by vividness
    neutrals.sort(reverse=True)
    accents.sort(reverse=True)

    bg = neutrals[0][2] if neutrals else "#FFFFFF"
    bg_lum = neutrals[0][1] if neutrals else 1.0
    dark = bg_lum < 0.4
    # text = the neutral with the most opposite luminance to the background
    if neutrals:
        text = (max(neutrals, key=lambda t: t[1]) if dark
                else min(neutrals, key=lambda t: t[1]))[2]
    else:
        text = "#F4F5FB" if dark else "#0F172A"
    ranked = [h for _, h in accents]
    primary = ranked[0] if ranked else ("#58A6FF" if dark else "#2563EB")
    secondary = _pick_secondary(primary, ranked, dark)
    return _complete_palette(primary, secondary, bg, text, dark)


def _pick_secondary(primary: str, ranked: list[str], dark: bool) -> str:
    ph = _hue(primary)
    for h in ranked[1:]:
        if abs(((_hue(h) - ph + 180) % 360) - 180) > 25:  # a distinct hue
            return h
    if len(ranked) > 1:
        return ranked[1]
    return "#3FB950" if dark else "#0EA5E9"


def _json_obj(text: str) -> dict | None:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(json)?", "", text).rsplit("```", 1)[0].strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.DOTALL)
        if m:
            try:
                return json.loads(m.group(0))
            except json.JSONDecodeError:
                return None
    return None


_VLM_PROMPT = (
    "You are a senior brand designer. This is a screenshot of a company's website. "
    "Identify the BRAND's visual identity from the logo, hero, headings and primary "
    "buttons. IGNORE generic UI colours that aren't brand identity: WhatsApp green, "
    "social-media icons, star ratings, stock-photo colours, cookie banners. "
    "Return ONLY a JSON object, no prose:\n"
    '{"name": str, "dark": bool, "primary": "#rrggbb", "secondary": "#rrggbb", '
    '"bg": "#rrggbb", "text": "#rrggbb"}\n'
    "primary = the dominant brand / call-to-action colour; secondary = a complementary "
    "brand colour; bg = the main page background; text = the body text colour. "
    "Use 6-digit hex. If the brand is monochrome, pick a tasteful secondary."
)


def _vlm_palette(path: Path) -> tuple[BrandPalette, str] | None:
    """Best path: a vision model reads the screenshot and names the brand palette.
    Returns (palette, brand_name) or None. Uses OpenRouter (OpenAI-compatible)."""
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key:
        return None
    model = os.environ.get("OPENROUTER_VISION_MODEL", "qwen/qwen3-vl-32b-instruct")
    b64 = base64.b64encode(path.read_bytes()).decode()
    body = json.dumps({
        "model": model, "max_tokens": 600,
        "messages": [{"role": "user", "content": [
            {"type": "text", "text": _VLM_PROMPT},
            {"type": "image_url", "image_url": {"url": "data:image/png;base64," + b64}},
        ]}],
    }).encode()
    req = urllib.request.Request(
        "https://openrouter.ai/api/v1/chat/completions", data=body,
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json",
                 "HTTP-Referer": "https://deckforge.local", "X-Title": "DeckForge"})
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            data = json.loads(r.read().decode("utf-8"))
        txt = data["choices"][0]["message"]["content"]
        if isinstance(txt, list):  # some models return content as parts
            txt = "".join(p.get("text", "") for p in txt if isinstance(p, dict))
        d = _json_obj(txt)
        if not d:
            return None
        pal = _complete_palette(d.get("primary"), d.get("secondary"),
                                d.get("bg"), d.get("text"), bool(d.get("dark")))
        return pal, str(d.get("name", "") or "")
    except Exception:  # noqa: BLE001
        return None


def ingest_url(url: str) -> BrandKit:
    """Brand-DNA extraction from a public page → an (unsaved) BrandKit.

    Palette comes from a rendered SCREENSHOT (real pixels — logo, hero, buttons)
    when a browser is available; otherwise we fall back to scraping colours from
    CSS. Fonts and name always come from the HTML."""
    html = _fetch(url)
    blob = html
    # pull in a few same-doc stylesheets for richer font signal
    for href in re.findall(r'<link[^>]+rel=["\']?stylesheet[^>]*>', html, re.I)[:3]:
        m = re.search(r'href=["\']([^"\']+)', href)
        if not m:
            continue
        css_url = urljoin(url, m.group(1))
        try:
            blob += "\n" + _fetch(css_url, cap=500_000)
        except Exception:  # noqa: BLE001
            pass

    palette, vlm_name = None, ""
    shot = _screenshot(url)
    if shot:
        try:
            vlm = _vlm_palette(shot)            # 1) vision model (best)
            if vlm:
                palette, vlm_name = vlm
            if palette is None:                 # 2) pixel quantisation
                palette = palette_from_image(shot)
        except Exception:  # noqa: BLE001
            palette = None
        finally:
            shot.unlink(missing_ok=True)
    if palette is None:                         # 3) scrape CSS colours
        palette = derive_palette(collect_colors(blob))
    fonts = _extract_fonts(blob)
    heading = fonts[0] if fonts else "Inter"
    body = fonts[1] if len(fonts) > 1 else heading

    name = vlm_name.strip()
    if not name:
        m = re.search(r'<meta[^>]+property=["\']og:site_name["\'][^>]+content=["\']([^"\']+)', html, re.I)
        if m:
            name = m.group(1).strip()
    if not name:
        m = re.search(r"<title[^>]*>([^<]+)</title>", html, re.I)
        if m:
            name = re.split(r"[|\-–—:]", m.group(1).strip())[0].strip()
    if not name:
        name = (urlparse(url).hostname or "Brand").replace("www.", "")

    return BrandKit(name=name[:48] or "Brand", palette=palette,
                    heading_font=heading, body_font=body,
                    logo_text=name[:24], source_url=url)


def ingest_logo(image_path: Path, name: str = "") -> BrandKit:
    """Brand kit from an UPLOADED IMAGE (a logo / brand asset): quantise its
    pixels into a palette with the same machinery the URL screenshot path uses."""
    palette = palette_from_image(image_path)
    label = (name or "Logo brand").strip()[:48]
    return BrandKit(name=label, palette=palette, heading_font="Inter",
                    body_font="Inter", logo_text=label[:24], source_url="")


# ---- brand store -----------------------------------------------------------
def list_brands() -> list[dict]:
    out = []
    for p in BRANDS_DIR.glob("*.json"):
        try:
            b = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        out.append({"id": b.get("id", p.stem), "name": b.get("name", "Brand"),
                    "primary": b.get("palette", {}).get("primary", "#2563EB"),
                    "dark": b.get("palette", {}).get("dark", False)})
    return out


def get_brand(brand_id: str) -> BrandKit | None:
    p = BRANDS_DIR / f"{brand_id}.json"
    if not p.exists():
        return None
    return BrandKit(**json.loads(p.read_text(encoding="utf-8")))


def save_brand(brand: BrandKit) -> str:
    brand.id = brand.id or uuid.uuid4().hex[:12]
    (BRANDS_DIR / f"{brand.id}.json").write_text(
        json.dumps(brand.model_dump(), indent=2, ensure_ascii=False), encoding="utf-8")
    return brand.id


def delete_brand(brand_id: str) -> bool:
    p = BRANDS_DIR / f"{brand_id}.json"
    if p.exists():
        p.unlink()
        return True
    return False


# ---- brand-aware chart recolouring -----------------------------------------
def brand_recolor(deck: DeckIR) -> DeckIR:
    """Recolour multi-series charts to the brand palette so data-viz is on-brand.
    Uses an OKLCH categorical ramp derived from the brand's primary hue (a
    harmonious, distinguishable family) rather than just primary/secondary.
    No-op when the deck has no brand."""
    if not deck.brand:
        return deck
    p = deck.brand.palette
    try:
        from palette_gen import chart_ramp
        ramp = chart_ramp(p.primary, n=10, dark=p.dark)
    except Exception:  # noqa: BLE001
        ramp = [p.primary, p.secondary, p.text, p.muted]
    d = deck.model_copy(deep=True)
    for sl in d.slides:
        if sl.archetype != "chart":
            continue
        c = sl.content
        # any chart that carries per-element colour lists gets the ramp
        for key in ("segments", "series"):
            for i, item in enumerate(c.get(key, []) or []):
                if isinstance(item, dict):
                    item["color"] = ramp[i % len(ramp)]
    return d
