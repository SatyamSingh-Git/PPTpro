"""
Render & export (Phase 0/1) — wraps the deckforge engine behind functions the
API calls. HTML and editable PPTX come straight from the engine; PDF is the
headless-Chrome path lifted from build.py with its hard-won quirk fixes
(isolated --user-data-dir, old --headless, filters disabled in print CSS —
build-plan failure #10).

Outputs are written under server/data/exports — inside e:\\PPT only.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path

from assets import ASSETS_DIR
from branding import brand_recolor, build_theme
from critics import auto_repair
from databind import compute_bindings
from deckforge import media as dfmedia
from deckforge import render_html, render_pptx, validate
from ir import DeckIR, slugify
from store import EXPORTS_DIR


def _prepare(deck: DeckIR):
    """The render pipeline: compute bound data → on-brand colours → repair →
    resolve theme. Everything downstream renders from this."""
    deck, _ = compute_bindings(deck)   # numbers computed from data, never authored
    deck = brand_recolor(deck)         # chart colours follow the brand
    deck, _ = auto_repair(deck)        # mechanical fixes (fmt, spans, …)
    return deck, build_theme(deck)     # brand overrides theme when present


def _inline_images(engine_deck):
    """Replace served-asset/URL image srcs with data URIs so exported HTML/PDF is
    portable (file:// has no server origin to resolve /api/assets/<id>)."""
    for s in engine_deck.slides:
        if getattr(s, "bg_image", ""):
            s.bg_image = dfmedia.to_data_uri(s.bg_image, ASSETS_DIR)
        for m in (getattr(s, "media", None) or []):
            if isinstance(m, dict) and m.get("src"):
                m["src"] = dfmedia.to_data_uri(m["src"], ASSETS_DIR)
    return engine_deck

_CHROME_CANDIDATES = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]


def find_browser() -> str | None:
    for c in _CHROME_CANDIDATES:
        if os.path.exists(c):
            return c
    return None


def render_deck_html(deck: DeckIR, inline_images: bool = False) -> str:
    """Full self-contained HTML deck — the same engine the editor previews with.
    Runs the full prepare pipeline so bound data, brand and repairs are applied
    and a hand-edited IR can never crash the renderer. `inline_images` embeds
    images as data URIs for portable export (the live preview keeps URLs)."""
    deck, theme = _prepare(deck)
    ed = deck.to_deck()
    if inline_images:
        _inline_images(ed)
    return render_html(ed, theme)


def render_deck_slot(deck: DeckIR, idx: int) -> str:
    """ONE slide's .slot fragment through the same prepare pipeline — lets the
    editor splice a single edited slide into the live preview (fast path)."""
    from deckforge.html_render import render_slot
    deck, theme = _prepare(deck)
    return render_slot(deck.to_deck(), theme, idx)


# ── interactive microsite export ─────────────────────────────────────────────
_MICROSITE_JS = """
<style id="ms-css">
html,body{overflow:hidden!important}
.slot{position:fixed!important;inset:0;display:flex;align-items:center;justify-content:center;
  opacity:0;pointer-events:none;transition:opacity .45s ease;margin:0!important}
.slot.ms-on{opacity:1;pointer-events:auto}
#ms-bar{position:fixed;left:0;right:0;bottom:0;height:46px;z-index:99;display:flex;align-items:center;
  justify-content:center;gap:18px;font:600 13px system-ui,sans-serif;color:#cfd5e4;
  background:linear-gradient(transparent,rgba(0,0,0,.55))}
#ms-bar button{background:rgba(255,255,255,.12);color:#fff;border:none;border-radius:999px;
  width:34px;height:34px;font-size:15px;cursor:pointer}
#ms-bar button:hover{background:rgba(255,255,255,.25)}
#ms-prog{position:fixed;top:0;left:0;height:3px;z-index:99;background:#7c5cff;transition:width .3s}
</style>
<div id="ms-prog"></div>
<div id="ms-bar">
  <button id="ms-prev" title="Previous">&#8249;</button>
  <span id="ms-pos">1</span>
  <button id="ms-next" title="Next">&#8250;</button>
  <button id="ms-fs" title="Fullscreen">&#x26F6;</button>
</div>
<script>
(function(){
  var slots=[].slice.call(document.querySelectorAll('.slot')),i=0;
  function go(n){i=Math.max(0,Math.min(slots.length-1,n));
    slots.forEach(function(s,j){s.classList.toggle('ms-on',j===i)});
    document.getElementById('ms-pos').textContent=(i+1)+' / '+slots.length;
    document.getElementById('ms-prog').style.width=((i+1)/slots.length*100)+'%';
    if(location.hash!=='#'+(i+1)) history.replaceState(null,'','#'+(i+1));}
  document.getElementById('ms-prev').onclick=function(){go(i-1)};
  document.getElementById('ms-next').onclick=function(){go(i+1)};
  document.getElementById('ms-fs').onclick=function(){
    document.fullscreenElement?document.exitFullscreen():document.documentElement.requestFullscreen()};
  document.addEventListener('keydown',function(e){
    if(['ArrowRight','ArrowDown',' ','PageDown'].indexOf(e.key)>=0){go(i+1);e.preventDefault()}
    else if(['ArrowLeft','ArrowUp','PageUp'].indexOf(e.key)>=0){go(i-1);e.preventDefault()}
    else if(e.key==='f'||e.key==='F'){document.getElementById('ms-fs').click()}});
  var t0=null;
  document.addEventListener('touchstart',function(e){t0=e.changedTouches[0].clientX});
  document.addEventListener('touchend',function(e){if(t0==null)return;
    var dx=e.changedTouches[0].clientX-t0;if(Math.abs(dx)>40)go(i+(dx<0?1:-1));t0=null});
  go(Math.max(0,(parseInt(location.hash.slice(1),10)||1)-1));
})();
</script>
"""


def export_microsite(deck: DeckIR) -> str:
    """A single self-contained share.html: the full deck with slide-by-slide
    navigation, keyboard/touch controls, progress bar and fullscreen — a
    polished no-login share vehicle (images inlined as data URIs)."""
    html = render_deck_html(deck, inline_images=True)
    return html.replace("</body>", _MICROSITE_JS + "</body>")


def validate_deck(deck: DeckIR) -> list[str]:
    """The engine's anti-pattern pass (density / contrast / overflow)."""
    return validate(deck.to_deck(), build_theme(deck))


def export_pptx(deck: DeckIR) -> Path:
    """Native, fully editable .pptx — the no-flatten differentiator vs Gamma."""
    deck, theme = _prepare(deck)
    out = EXPORTS_DIR / f"{slugify(deck.title)}-{uuid.uuid4().hex[:6]}.pptx"
    render_pptx(deck.to_deck(), theme, str(out), asset_dir=ASSETS_DIR)
    return out


def export_html(deck: DeckIR) -> Path:
    out = EXPORTS_DIR / f"{slugify(deck.title)}-{uuid.uuid4().hex[:6]}.html"
    out.write_text(render_deck_html(deck, inline_images=True), encoding="utf-8")
    return out


def export_microsite_file(deck: DeckIR) -> Path:
    out = EXPORTS_DIR / f"{slugify(deck.title)}-share-{uuid.uuid4().hex[:6]}.html"
    out.write_text(export_microsite(deck), encoding="utf-8")
    return out


def export_pdf(deck: DeckIR) -> Path | None:
    """HTML → pixel-perfect PDF via headless Chrome. Returns None if no browser."""
    browser = find_browser()
    if not browser:
        return None
    stem = f"{slugify(deck.title)}-{uuid.uuid4().hex[:6]}"
    html_path = EXPORTS_DIR / f"{stem}.html"
    pdf_path = EXPORTS_DIR / f"{stem}.pdf"
    html_path.write_text(render_deck_html(deck, inline_images=True), encoding="utf-8")
    profile = Path(tempfile.gettempdir()) / f"deckforge_{uuid.uuid4().hex[:8]}"
    cmd = [
        browser, "--headless", "--disable-gpu", "--no-sandbox",
        "--no-first-run", "--no-default-browser-check",
        f"--user-data-dir={profile}", "--no-pdf-header-footer",
        "--virtual-time-budget=10000",
        f"--print-to-pdf={pdf_path}", html_path.as_uri(),
    ]
    try:
        subprocess.run(cmd, capture_output=True, timeout=120)
    except Exception:  # noqa: BLE001
        return None
    finally:
        shutil.rmtree(profile, ignore_errors=True)
    if pdf_path.exists() and pdf_path.stat().st_size > 0:
        return pdf_path
    return None
