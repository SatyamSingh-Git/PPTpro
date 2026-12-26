"""
Editable-PPTX renderer -- the differentiator vs Gamma.

Builds a NATIVE .pptx with python-pptx: real text boxes, rounded-rectangle
cards, linear-gradient fills, styled tables and EDITABLE native charts
(column / line / doughnut / radar). Nothing is flattened to an image, so the
recipient can edit every word, recolour every shape and re-bind chart data in
PowerPoint -- exactly what Gamma's export cannot do.

Fonts use Windows/Office-safe families (Segoe UI / Georgia) so the deck looks
right on any machine with no font install; the design tokens otherwise mirror
the HTML renderer.
"""
from __future__ import annotations

from pptx import Presentation
from pptx.chart.data import BubbleChartData, CategoryChartData, XyChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import (XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION,
                             XL_MARKER_STYLE)
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

from .schema import Deck, Slide
from .theme import Theme, hex_to_rgb
from .assets import heat_ramp, _lum

import threading

EMU_IN = 914400
SW, SH = 13.333, 7.5
MX, MY = 0.78, 0.66
CW = SW - 2 * MX
# Magic Resize: builders read the module-level SW/CW; render_pptx swaps them to the
# target size under a lock (height stays 7.5 so the height-tuned builders never break).
_DIM_LOCK = threading.Lock()


def _rgb(hex_color: str) -> RGBColor:
    r, g, b = hex_to_rgb(hex_color)
    return RGBColor(r, g, b)


def _blend(a: str, b: str, t: float) -> str:
    ar, ag, ab = hex_to_rgb(a)
    br, bg, bb = hex_to_rgb(b)
    return "#%02X%02X%02X" % (round(ar + (br - ar) * t),
                              round(ag + (bg - ag) * t),
                              round(ab + (bb - ab) * t))


# ----------------------------------------------------------------- low level
def _fit_size(paras, w, h, max_size, *, min_size=9.0, line_spacing=1.3,
              char_w=0.53, pad=0.92):
    """Largest font size (<= max_size) at which the wrapped text fits the box.
    A deterministic stand-in for the auto-fit the HTML engine gets for free —
    so rich multi-agent content stops overflowing fixed PPTX boxes."""
    box_w_pt = max(w, 0.3) * 72.0
    box_h_pt = max(h, 0.2) * 72.0 * pad
    size = float(max_size)
    while size > min_size:
        cpl = max(1, int(box_w_pt / (size * char_w)))
        lines = 0
        for seg in paras:
            for sub in str(seg).split("\n"):
                lines += max(1, -(-len(sub) // cpl))   # ceil division
        if lines * size * line_spacing <= box_h_pt:
            return size
        size -= 0.5
    return min_size


def _no_line(shape):
    shape.line.fill.background()


def _solid(shape, hex_color):
    shape.fill.solid()
    shape.fill.fore_color.rgb = _rgb(hex_color)


def _gradient(shape, c0, c1, angle=90):
    shape.fill.gradient()
    try:
        shape.fill.gradient_angle = angle
    except Exception:
        pass
    stops = shape.fill.gradient_stops
    stops[0].position = 0.0
    stops[0].color.rgb = _rgb(c0)
    stops[1].position = 1.0
    stops[1].color.rgb = _rgb(c1)


def _round(shape, frac=0.08):
    try:
        shape.adjustments[0] = frac
    except Exception:
        pass


def rect(slide, x, y, w, h, fill=None, line=None, line_w=1.0, rounded=False, radius=0.08):
    shp = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE,
        Inches(x), Inches(y), Inches(w), Inches(h))
    if rounded:
        _round(shp, radius)
    shp.shadow.inherit = False
    if fill is None:
        shp.fill.background()
    else:
        _solid(shp, fill)
    if line is None:
        _no_line(shp)
    else:
        shp.line.color.rgb = _rgb(line)
        shp.line.width = Pt(line_w)
    return shp


def text(slide, x, y, w, h, runs, *, size=19, color="#FFFFFF", font="Segoe UI",
         bold=False, italic=False, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP,
         line_spacing=1.15, space_after=0, upper=False, wrap=True,
         fit=True, min_size=9.0):
    """runs may be a string, a list of paragraph-strings, or a list of
    (text, overrides-dict) tuples for per-paragraph styling.

    fit=True (default) shrinks the font so the text fits the box (matching the
    HTML engine's wrapping), and PowerPoint's shrink-on-overflow is set as a
    backstop so it's always correct when opened."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = wrap
    tf.vertical_anchor = anchor
    for m in ("margin_left", "margin_right", "margin_top", "margin_bottom"):
        setattr(tf, m, 0)
    if isinstance(runs, str):
        runs = [runs]
    # compute a fit ratio from the default size against the box
    scale = 1.0
    if fit and size > 0:
        paras = [(it[0] if isinstance(it, tuple) else it) for it in runs]
        scale = _fit_size(paras, w, h, size, min_size=min_size,
                          line_spacing=line_spacing) / size
        try:
            tf.auto_size = MSO_AUTO_SIZE.SHRINK_TEXT_ON_OVERFLOW
        except Exception:
            pass
    first = True
    for item in runs:
        ov = {}
        if isinstance(item, tuple):
            item, ov = item
        p = tf.paragraphs[0] if first else tf.add_paragraph()
        first = False
        p.alignment = ov.get("align", align)
        p.line_spacing = ov.get("line_spacing", line_spacing)
        if space_after:
            p.space_after = Pt(ov.get("space_after", space_after))
        r = p.add_run()
        r.text = (item.upper() if (ov.get("upper", upper)) else item)
        f = r.font
        f.size = Pt(round(ov.get("size", size) * scale, 1))
        f.name = ov.get("font", font)
        f.bold = ov.get("bold", bold)
        f.italic = ov.get("italic", italic)
        f.color.rgb = _rgb(ov.get("color", color))
        if ov.get("upper", upper):
            _set_spacing(r, 180)
    return tb


def _set_spacing(run, hundredths_pt):
    rPr = run._r.get_or_add_rPr()
    rPr.set("spc", str(int(hundredths_pt)))


# Render-scoped background-image context (single-threaded render → module global is
# safe). Set per slide by render_pptx so every existing _bg() call site stays as-is.
_BGCTX: dict = {}


def _solid_alpha(shape, hex_color, alpha):
    """Solid fill at a given alpha (0..1) via the OOXML alpha element."""
    shape.fill.solid()
    shape.fill.fore_color.rgb = _rgb(hex_color)
    sf = shape.fill._xPr.find(qn("a:solidFill"))
    if sf is not None:
        srgb = sf.find(qn("a:srgbClr"))
        if srgb is not None:
            srgb.append(srgb.makeelement(qn("a:alpha"), {"val": str(int(alpha * 100000))}))


def _soft_edge(shape, radius_in=0.4):
    """Feather a shape's edge to transparent (OOXML softEdge) — turns a flat shape
    into a soft glow/bloom. Native + editable (no rasterized PNG)."""
    try:
        spPr = shape._element.spPr
        for el in spPr.findall(qn("a:effectLst")):
            spPr.remove(el)
        eff = spPr.makeelement(qn("a:effectLst"), {})
        eff.append(eff.makeelement(qn("a:softEdge"), {"rad": str(int(radius_in * 914400))}))
        spPr.append(eff)
    except Exception:  # noqa: BLE001
        pass


def _bg(slide, t: Theme, feature=False):
    p = t.palette
    img = _BGCTX.get("img")
    if img:                              # full-bleed background image + optional scrim
        try:
            slide.shapes.add_picture(img, Inches(-0.06), Inches(-0.06),
                                     Inches(SW + 0.12), Inches(SH + 0.12))
        except Exception:  # noqa: BLE001
            rect(slide, -0.06, -0.06, SW + 0.12, SH + 0.12, fill=p.bg)
        scrim = _BGCTX.get("scrim", 0)
        if scrim and scrim > 0:
            sc = rect(slide, -0.06, -0.06, SW + 0.12, SH + 0.12)
            _solid_alpha(sc, "#000000", min(0.85, float(scrim)))
        return
    if feature:
        c1 = _blend(p.bg, p.primary, 0.28 if p.dark else 0.12)
        r = rect(slide, -0.06, -0.06, SW + 0.12, SH + 0.12)
        _gradient(r, p.bg, c1, angle=125)
        # accent glow corner
        orb = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(SW - 3.2),
                                     Inches(SH - 3.4), Inches(5.2), Inches(5.2))
        _solid(orb, _blend(p.bg, p.secondary, 0.5 if p.dark else 0.22))
        _no_line(orb)
        orb.shadow.inherit = False
    else:
        rect(slide, -0.06, -0.06, SW + 0.12, SH + 0.12, fill=p.bg)


def _kicker(slide, t: Theme, txt, y=MY, center=False):
    if not txt:
        return
    p = t.palette
    al = PP_ALIGN.CENTER if center else PP_ALIGN.LEFT
    text(slide, MX, y, CW, 0.32, txt, size=13.5, color=p.primary, bold=True,
         font=t.fonts.body_pptx, align=al, upper=True)


def _head(slide, t: Theme, sl: Slide, y=MY):
    p = t.palette
    _kicker(slide, t, sl.get("kicker", ""), y=y)
    text(slide, MX, y + 0.34, CW, 1.12, sl.get("title", ""), size=31,
         color=p.text, bold=True, font=t.fonts.heading_pptx, line_spacing=1.06,
         anchor=MSO_ANCHOR.TOP)
    if sl.get("subtitle"):
        text(slide, MX, y + 1.2, CW * 0.84, 0.55, sl.get("subtitle"), size=16,
             color=p.muted, font=t.fonts.body_pptx, line_spacing=1.3)


def _pagenum(slide, t: Theme, idx, total):
    text(slide, SW - 2.0, SH - 0.5, 1.6, 0.3,
         f"{idx:02d} / {total:02d}", size=10.5, color=t.palette.muted,
         align=PP_ALIGN.RIGHT, font=t.fonts.body_pptx)


def _caption(slide, t: Theme, sl: Slide):
    if sl.get("caption"):
        p = t.palette
        faint = _blend(p.muted, p.bg, 0.42)   # tertiary tone (matches HTML --faint)
        text(slide, MX, SH - 0.78, CW, 0.4, sl.get("caption"), size=11.5,
             color=faint, font=t.fonts.body_pptx)


# ----------------------------------------------------------------- archetypes
def _cover(slide, t, sl, idx, total):
    p = t.palette
    _bg(slide, t, feature=True)
    _kicker(slide, t, sl.get("kicker", ""), y=2.05)
    text(slide, MX, 2.45, CW, 2.1, sl.get("title", ""), size=58, color=p.text,
         bold=True, font=t.fonts.heading_pptx, line_spacing=1.0)
    text(slide, MX, 4.7, CW * 0.82, 1.7, sl.get("subtitle", ""), size=20,
         color=p.muted, font=t.fonts.body_pptx, line_spacing=1.35)
    if sl.get("footer"):
        text(slide, MX, SH - 0.74, CW, 0.34, sl.get("footer"), size=12.5,
             color=p.muted, font=t.fonts.body_pptx)


def _section(slide, t, sl, idx, total):
    p = t.palette
    _bg(slide, t, feature=True)
    text(slide, MX, 2.5, CW, 0.5, sl.get("num", ""), size=20, color=p.primary,
         bold=True, font=t.fonts.heading_pptx)
    text(slide, MX, 2.95, CW, 1.5, sl.get("title", ""), size=43, color=p.text,
         bold=True, font=t.fonts.heading_pptx, line_spacing=1.04)
    if sl.get("subtitle"):
        text(slide, MX, 4.55, CW * 0.84, 1.7, sl.get("subtitle"), size=18,
             color=p.muted, font=t.fonts.body_pptx, line_spacing=1.35)


def _agenda(slide, t, sl, idx, total):
    p = t.palette
    _bg(slide, t)
    _head(slide, t, sl)
    items = sl.get("items", [])
    y0 = MY + 1.5
    row_h = (SH - y0 - 0.7) / max(len(items), 1)
    for i, it in enumerate(items):
        y = y0 + i * row_h
        text(slide, MX, y, 0.7, row_h, f"{i+1:02d}", size=20, color=p.primary,
             bold=True, font=t.fonts.heading_pptx, anchor=MSO_ANCHOR.MIDDLE)
        text(slide, MX + 0.85, y, CW - 0.85, row_h, it, size=21, color=p.text,
             font=t.fonts.body_pptx, anchor=MSO_ANCHOR.MIDDLE)
        ln = rect(slide, MX, y + row_h - 0.02, CW, 0.012, fill=p.border)


def _kpi(slide, t, sl, idx, total):
    p = t.palette
    _bg(slide, t)
    _head(slide, t, sl)
    items = sl.get("items", [])
    n = len(items)
    gap = 0.3
    cw = (CW - gap * (n - 1)) / n
    y = MY + 1.7
    ch = 3.0
    # fit the headline value to the card width: shrink for many cards / long values
    # (e.g. "Rs 4,20,000 Cr") so it never runs past the card, mirroring the HTML.
    longest = max((len(str(it.get("value", ""))) for it in items), default=4)
    vfs = max(22, min(58, int((cw - 0.7) * 72 / (0.58 * max(longest, 4)))))
    for i, it in enumerate(items):
        x = MX + i * (cw + gap)
        card = rect(slide, x, y, cw, ch, fill=p.surface, line=p.border,
                    rounded=True, radius=0.07)
        text(slide, x + 0.35, y + 0.4, cw - 0.7, 1.4, it.get("value", ""),
             size=vfs, color=p.primary, bold=True, font=t.fonts.heading_pptx,
             anchor=MSO_ANCHOR.MIDDLE)
        text(slide, x + 0.35, y + 1.85, cw - 0.7, 0.9, it.get("label", ""),
             size=15.5, color=p.muted, font=t.fonts.body_pptx, line_spacing=1.3)
    _caption(slide, t, sl)


def _stat(slide, t, sl, idx, total):
    p = t.palette
    _bg(slide, t, feature=True)
    _kicker(slide, t, sl.get("kicker", ""), y=1.8)
    # soft accent glow behind the hero number (native softEdge ellipse, not a PNG)
    glow = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(MX - 0.2), Inches(2.15),
                                  Inches(3.6), Inches(2.5))
    glow.shadow.inherit = False
    _no_line(glow)
    _solid_alpha(glow, p.primary, 0.18)
    _soft_edge(glow, 0.5)
    text(slide, MX, 2.1, CW, 2.4, sl.get("value", ""), size=150, color=p.primary,
         bold=True, font=t.fonts.heading_pptx, line_spacing=0.9)
    text(slide, MX, 4.8, CW * 0.74, 1.95, sl.get("context", ""), size=22,
         color=p.text, font=t.fonts.body_pptx, line_spacing=1.4)
    _caption(slide, t, sl)


def _bento(slide, t, sl, idx, total):
    p = t.palette
    _bg(slide, t)
    _head(slide, t, sl)
    tiles = sl.get("tiles", [])
    n = len(tiles)
    # adaptive grid: 1-3 → one row, 4 → 2x2, 5-6 → 3 cols (cleaner proportions)
    cols = sl.get("cols") or (n if n <= 3 else (2 if n == 4 else 3))
    rows = (n + cols - 1) // cols
    y0 = MY + 1.55
    gap = 0.26
    cw = (CW - gap * (cols - 1)) / cols
    ch = (SH - y0 - 0.5 - gap * (rows - 1)) / rows
    body_y = 1.62                          # title gets a real 2-line band above this
    for i, tl in enumerate(tiles):
        r, c = divmod(i, cols)
        x = MX + c * (cw + gap)
        y = y0 + r * (ch + gap)
        rect(slide, x, y, cw, ch, fill=p.surface, line=p.border, rounded=True, radius=0.06)
        rect(slide, x + 0.3, y + 0.3, 0.54, 0.54, fill=_blend(p.bg, p.primary, 0.22),
             rounded=True, radius=0.3)
        text(slide, x + 0.3, y + 0.28, 0.54, 0.54, "+", size=20, color=p.primary,
             bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE,
             font=t.fonts.heading_pptx, fit=False)
        text(slide, x + 0.3, y + 0.96, cw - 0.6, 0.62, tl.get("title", ""),
             size=18, color=p.text, bold=True, font=t.fonts.heading_pptx, line_spacing=1.05)
        if tl.get("body"):
            text(slide, x + 0.3, y + body_y, cw - 0.6, max(0.32, ch - body_y - 0.22),
                 tl.get("body"), size=13.5, color=p.muted, font=t.fonts.body_pptx,
                 line_spacing=1.32)


def _comparison(slide, t, sl, idx, total):
    p = t.palette
    _bg(slide, t)
    _head(slide, t, sl)
    cols = sl.get("columns", [])
    rows_data = sl.get("rows", [])
    hl = sl.get("highlight", 1)
    nrows = len(rows_data) + 1
    ncols = len(cols)
    y0 = MY + 1.55
    tbl_h = SH - y0 - 0.5
    gx = slide.shapes.add_table(nrows, ncols, Inches(MX), Inches(y0),
                                Inches(CW), Inches(tbl_h)).table
    # disable banded style by setting first-row off later; set col widths
    label_w = 3.4
    other = (CW - label_w) / (ncols - 1)
    gx.columns[0].width = Inches(label_w)
    for c in range(1, ncols):
        gx.columns[c].width = Inches(other)
    # distribute row heights evenly as a hint (PowerPoint grows only if needed)
    rh = Inches(tbl_h / nrows)
    for r in range(nrows):
        gx.rows[r].height = rh
    # header
    for c, name in enumerate(cols):
        cell = gx.cell(0, c)
        _cell_fill(cell, p.primary if c == hl else p.surface2)
        _cell_text(cell, name, size=14, bold=True,
                   color="#FFFFFF" if c == hl else p.text,
                   font=t.fonts.heading_pptx,
                   align=PP_ALIGN.LEFT if c == 0 else PP_ALIGN.CENTER)
    # cell-centre geometry (tables can't host shapes, so Harvey balls are free
    # autoshapes positioned over the cells using the col widths / row heights set above)
    from .diagram_kit import harvey_level
    col_x = [MX]
    for c in range(ncols):
        col_x.append(col_x[-1] + (label_w if c == 0 else other))
    row_h_in = tbl_h / nrows
    # body
    for r, row in enumerate(rows_data, 1):
        for c, val in enumerate(row):
            cell = gx.cell(r, c)
            base = p.surface if r % 2 else p.surface2
            _cell_fill(cell, _blend(base, p.primary, 0.10) if c == hl else base)
            lvl = harvey_level(val) if c != 0 else None
            if lvl is not None:
                _cell_text(cell, "", size=12.5, color=p.text, font=t.fonts.body_pptx)
                cx = col_x[c] + (col_x[c + 1] - col_x[c]) / 2
                cy = y0 + (r + 0.5) * row_h_in
                _harvey_pptx(slide, cx, cy, min(row_h_in * 0.5, 0.32), lvl, p)
            elif val is True:
                _cell_text(cell, "✓", size=16, bold=True, color="#16C784",
                           font=t.fonts.body_pptx, align=PP_ALIGN.CENTER)
            elif val is False:
                _cell_text(cell, "—", size=16, color=p.muted,
                           font=t.fonts.body_pptx, align=PP_ALIGN.CENTER)
            else:
                _cell_text(cell, str(val), size=12.5,
                           bold=(c == 0), color=p.text if c == 0 else p.muted,
                           font=t.fonts.body_pptx,
                           align=PP_ALIGN.LEFT if c == 0 else PP_ALIGN.CENTER)


def _harvey_pptx(slide, cx, cy, d, level, p):
    """A native Harvey ball: outline ring + clockwise PIE wedge (level 0..4)."""
    ring = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(cx - d / 2), Inches(cy - d / 2),
                                  Inches(d), Inches(d))
    ring.shadow.inherit = False
    ring.fill.background()
    ring.line.color.rgb = _rgb(_blend(p.surface, p.text, 0.30))
    ring.line.width = Pt(1.25)
    if level >= 4:
        full = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(cx - d / 2), Inches(cy - d / 2),
                                      Inches(d), Inches(d))
        full.shadow.inherit = False
        _solid(full, p.primary); _no_line(full)
    elif level > 0:
        pie = slide.shapes.add_shape(MSO_SHAPE.PIE, Inches(cx - d / 2), Inches(cy - d / 2),
                                     Inches(d), Inches(d))
        pie.shadow.inherit = False
        _solid(pie, p.primary); _no_line(pie)
        try:
            pie.adjustments[0] = 270.0                       # start at 12 o'clock
            pie.adjustments[1] = (270.0 + 90.0 * level) % 360.0
        except Exception:
            pass


def _cell_fill(cell, hex_color):
    cell.fill.solid()
    cell.fill.fore_color.rgb = _rgb(hex_color)
    cell.margin_left = Inches(0.16)
    cell.margin_right = Inches(0.1)
    cell.margin_top = Inches(0.06)
    cell.margin_bottom = Inches(0.06)
    cell.vertical_anchor = MSO_ANCHOR.MIDDLE


def _cell_text(cell, s, *, size, color, font, bold=False, align=PP_ALIGN.LEFT):
    s = str(s)
    if len(s) > 45:        # shrink long copy so rows don't blow up the table height
        size = max(9.5, size - (len(s) - 45) / 26.0)
    tf = cell.text_frame
    tf.word_wrap = True
    try:
        tf.auto_size = MSO_AUTO_SIZE.SHRINK_TEXT_ON_OVERFLOW
    except Exception:
        pass
    cell.text = ""
    para = tf.paragraphs[0]
    para.alignment = align
    para.line_spacing = 1.08
    run = para.add_run()
    run.text = s
    run.font.size = Pt(round(size, 1))
    run.font.bold = bold
    run.font.name = font
    run.font.color.rgb = _rgb(color)


def _process(slide, t, sl, idx, total):
    p = t.palette
    _bg(slide, t)
    _head(slide, t, sl)
    steps = sl.get("steps", [])
    n = len(steps)
    gap = 0.26
    cw = (CW - gap * (n - 1)) / n
    y = MY + 1.9
    ch = 2.9
    for i, st in enumerate(steps):
        x = MX + i * (cw + gap)
        rect(slide, x, y, cw, ch, fill=p.surface, line=p.border, rounded=True, radius=0.07)
        text(slide, x + 0.3, y + 0.32, cw - 0.6, 0.4, f"{i+1:02d}", size=14,
             color=p.primary, bold=True, font=t.fonts.heading_pptx)
        text(slide, x + 0.3, y + 0.78, cw - 0.6, 0.7, st.get("title", ""),
             size=17, color=p.text, bold=True, font=t.fonts.heading_pptx, line_spacing=1.1)
        if st.get("body"):
            text(slide, x + 0.3, y + 1.5, cw - 0.6, ch - 1.6, st.get("body"),
                 size=13, color=p.muted, font=t.fonts.body_pptx, line_spacing=1.35)


def _split(slide, t, sl, idx, total):
    p = t.palette
    _bg(slide, t)
    lw = CW * 0.46
    _kicker(slide, t, sl.get("kicker", ""), y=MY + 0.4)
    text(slide, MX, MY + 0.8, lw, 1.4, sl.get("title", ""), size=33, color=p.text,
         bold=True, font=t.fonts.heading_pptx, line_spacing=1.05)
    body = sl.get("body", [])
    if isinstance(body, str):
        text(slide, MX, MY + 2.2, lw, 2.5, body, size=18, color=p.muted,
             font=t.fonts.body_pptx, line_spacing=1.5)
    else:
        paras = [(f"✓  {b}", {"size": 16.5, "color": p.text,
                                   "space_after": 10, "line_spacing": 1.3}) for b in body]
        text(slide, MX, MY + 2.2, lw, 3.4, paras, font=t.fonts.body_pptx)
    # right visual
    v = sl.get("visual", {})
    rx = MX + lw + 0.6
    rw = CW - lw - 0.6
    if v.get("kind") == "stack":
        items = v.get("items", [])
        y0 = MY + 0.7
        bh = 1.0
        bg2 = (SH - y0 - 0.7 - bh * len(items)) / max(len(items) - 1, 1) if len(items) > 1 else 0
        bg2 = min(bg2, 0.5)
        for i, b in enumerate(items):
            yy = y0 + i * (bh + bg2)
            rect(slide, rx, yy, rw, bh, fill=p.surface, line=p.border, rounded=True, radius=0.12)
            text(slide, rx + 0.3, yy, rw - 1.6, bh, [
                (b.get("title", ""), {"size": 16, "bold": True, "color": p.text,
                                      "font": t.fonts.heading_pptx, "line_spacing": 1.1}),
                (b.get("sub", ""), {"size": 12.5, "color": p.muted, "line_spacing": 1.1}),
            ], anchor=MSO_ANCHOR.MIDDLE, font=t.fonts.body_pptx)
            if b.get("tag"):
                tagw = 1.25
                tg = rect(slide, rx + rw - tagw - 0.25, yy + bh / 2 - 0.2, tagw, 0.4,
                          fill=_blend(p.bg, p.primary, 0.2), rounded=True, radius=0.5)
                text(slide, rx + rw - tagw - 0.25, yy + bh / 2 - 0.2, tagw, 0.4,
                     b["tag"], size=11, color=p.primary, bold=True,
                     align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, font=t.fonts.body_pptx)
            if i < len(items) - 1:
                rect(slide, rx + 0.5, yy + bh, 0.03, bg2, fill=p.primary)


def _chart(slide, t, sl, idx, total):
    p = t.palette
    _bg(slide, t)
    _head(slide, t, sl)
    y0 = MY + 1.7
    ch = SH - y0 - 0.8
    _native_chart(slide, t, sl.content, MX, y0, CW, ch)
    _caption(slide, t, sl)


# Chart kinds drawn with native autoshapes (no XL_CHART_TYPE) — still editable.
_SHAPE_CHART_KINDS = {"heatmap", "dumbbell", "lollipop", "marimekko", "candlestick"}
# Line-styled series (colour the line, not a fill).
_LINE_KINDS = {"line", "area", "radar", "slope"}


def _cyc(p):
    return [p.primary, p.secondary, _blend(p.muted, p.bg, 0.3), _blend(p.primary, p.bg, 0.4),
            "#F5A524", "#16C784", "#A78BFA", "#FF6B6B"]


def _native_chart(slide, t, c, x, y, w, h):
    p = t.palette
    kind = c.get("chart", "bar")
    if kind in _SHAPE_CHART_KINDS:
        _shape_chart(slide, t, c, x, y, w, h)
        return
    if kind in ("scatter", "bubble"):
        _xy_chart(slide, t, c, x, y, w, h)
        return
    cd = CategoryChartData()
    colors = None                       # optional explicit per-series colours
    if kind == "bar":
        cd.categories = c["cats"]
        cd.add_series("S", [float(v) for v in c["values"]])
        ctype = XL_CHART_TYPE.COLUMN_CLUSTERED
    elif kind == "line":
        cd.categories = c["labels"]
        cd.add_series("S", [float(v) for v in c["values"]])
        ctype = XL_CHART_TYPE.LINE_MARKERS
    elif kind == "donut":
        cd.categories = [s["label"] for s in c["segments"]]
        cd.add_series("S", [float(s["value"]) for s in c["segments"]])
        ctype = XL_CHART_TYPE.DOUGHNUT
    elif kind == "area":
        cd.categories = c["labels"]
        cd.add_series("S", [float(v) for v in c["values"]])
        ctype = XL_CHART_TYPE.AREA
    elif kind == "pie":
        cd.categories = [s.get("label", "") for s in c["segments"]]
        cd.add_series("S", [float(s["value"]) for s in c["segments"]])
        ctype = XL_CHART_TYPE.PIE
    elif kind == "radar":
        cd.categories = c["axes"]
        for s in c["series"]:
            cd.add_series(s["name"], [float(v) for v in s["values"]])
        ctype = XL_CHART_TYPE.RADAR
    elif kind in ("stacked", "stacked100"):
        cd.categories = c["cats"]
        colors = []
        for s in c["series"]:
            cd.add_series(s.get("name", ""), [float(v) for v in s.get("values", [])])
            colors.append(s.get("color"))
        ctype = XL_CHART_TYPE.COLUMN_STACKED_100 if kind == "stacked100" else XL_CHART_TYPE.COLUMN_STACKED
    elif kind == "slope":
        cd.categories = [c.get("left", "Before"), c.get("right", "After")]
        colors = []
        for s in c["series"]:
            cd.add_series(s.get("name", ""), [float(s.get("start", 0)), float(s.get("end", 0))])
            colors.append(s.get("color"))
        ctype = XL_CHART_TYPE.LINE_MARKERS
    elif kind == "combo":
        cd.categories = c["cats"]
        b, ln = c["bars"], c["line"]
        cd.add_series(b.get("name", "Bars"), [float(v) for v in b.get("values", [])])
        cd.add_series(ln.get("name", "Line"), [float(v) for v in ln.get("values", [])])
        colors = [b.get("color") or p.primary, ln.get("color") or p.secondary]
        ctype = XL_CHART_TYPE.COLUMN_CLUSTERED
    elif kind == "waterfall":
        cats, base, rise, signs, cum = [], [], [], [], 0.0
        for st in c["steps"]:
            v = float(st.get("value", 0)); typ = st.get("type", "delta")
            cats.append(st.get("label", ""))
            if typ in ("total", "start", "end"):
                base.append(0.0); rise.append(abs(v)); signs.append("total"); cum = v
            else:
                start = cum; cum += v
                base.append(min(start, cum)); rise.append(abs(v))
                signs.append("pos" if v >= 0 else "neg")
        cd.categories = cats
        cd.add_series("Base", base)
        cd.add_series("Delta", rise)
        ctype = XL_CHART_TYPE.COLUMN_STACKED
    elif kind == "tornado":
        cd.categories = c["cats"]
        L, R = c["left"], c["right"]
        cd.add_series(L.get("name", "Left"), [-abs(float(v)) for v in L.get("values", [])])
        cd.add_series(R.get("name", "Right"), [abs(float(v)) for v in R.get("values", [])])
        colors = [L.get("color") or p.secondary, R.get("color") or p.primary]
        ctype = XL_CHART_TYPE.BAR_CLUSTERED
    else:
        cd.categories = c.get("cats", ["A"])
        cd.add_series("S", [1.0])
        ctype = XL_CHART_TYPE.COLUMN_CLUSTERED
    gf = slide.shapes.add_chart(ctype, Inches(x), Inches(y), Inches(w), Inches(h), cd)
    chart = gf.chart
    chart.font.size = Pt(12)
    chart.font.name = t.fonts.body_pptx
    chart.font.color.rgb = _rgb(p.muted)
    multi = kind in ("radar", "donut", "pie", "stacked", "stacked100", "slope", "combo", "tornado")
    chart.has_legend = multi and kind != "waterfall"
    if chart.has_legend:
        chart.legend.position = (XL_LEGEND_POSITION.BOTTOM
                                 if kind in ("stacked", "stacked100", "combo", "tornado")
                                 else XL_LEGEND_POSITION.RIGHT)
        chart.legend.include_in_layout = False
    try:
        chart.has_title = False
    except Exception:
        pass
    cyc = _cyc(p)
    plot = chart.plots[0]
    if kind == "donut":
        pts = plot.series[0].points
        seg_colors = [s.get("color") for s in c["segments"]]
        for i, pt in enumerate(pts):
            pt.format.fill.solid()
            pt.format.fill.fore_color.rgb = _rgb(seg_colors[i % len(seg_colors)] or cyc[i % len(cyc)])
        try:
            plot.donut_hole_size = 62
        except Exception:
            pass
    elif kind == "waterfall":
        _style_waterfall(chart, p, signs)
    elif kind == "combo":
        bs = chart.series[0]
        bs.format.fill.solid(); bs.format.fill.fore_color.rgb = _rgb(colors[0])
        bs.format.line.fill.background()
        ls = chart.series[1]
        ls.format.line.color.rgb = _rgb(colors[1]); ls.format.line.width = Pt(2.5)
        try:
            ls.marker.style = XL_MARKER_STYLE.CIRCLE; ls.marker.size = 7
            ls.marker.format.fill.solid(); ls.marker.format.fill.fore_color.rgb = _rgb(colors[1])
        except Exception:
            pass
    else:
        for i, series in enumerate(chart.series):
            col = (colors[i] if colors and i < len(colors) and colors[i] else cyc[i % len(cyc)])
            if kind in _LINE_KINDS:
                series.format.line.color.rgb = _rgb(col)
                series.format.line.width = Pt(2.5)
                if kind == "slope":
                    try:
                        series.marker.style = XL_MARKER_STYLE.CIRCLE
                        series.marker.size = 8
                        series.marker.format.fill.solid()
                        series.marker.format.fill.fore_color.rgb = _rgb(col)
                    except Exception:
                        pass
            else:
                series.format.fill.solid()
                series.format.fill.fore_color.rgb = _rgb(col)
                series.format.line.fill.background()
    # stacking / overlap tweaks
    if kind in ("stacked", "stacked100", "waterfall"):
        try:
            plot.gap_width = 50
            plot.overlap = 100
        except Exception:
            pass
    if kind == "tornado":
        try:
            plot.gap_width = 40
            plot.overlap = 100
            chart.value_axis.tick_labels.number_format = "#,##0;#,##0"
            chart.value_axis.tick_labels.number_format_is_linked = False
        except Exception:
            pass
    if kind == "stacked100":
        try:
            chart.value_axis.tick_labels.number_format = "0%"
            chart.value_axis.tick_labels.number_format_is_linked = False
        except Exception:
            pass
    if kind == "combo":
        try:
            _combo_secondary_axis(chart)
        except Exception:
            pass                         # graceful: stays an editable clustered column
    # tidy value axis for bar/line
    if kind in ("bar", "line"):
        try:
            va = chart.value_axis
            va.has_major_gridlines = True
            va.major_gridlines.format.line.color.rgb = _rgb(p.border)
            va.major_gridlines.format.line.width = Pt(0.5)
            va.format.line.fill.background()
            ca = chart.category_axis
            ca.format.line.color.rgb = _rgb(p.border)
        except Exception:
            pass
        if kind == "bar":
            try:
                plot.gap_width = 80
                plot.has_data_labels = True
                dl = plot.data_labels
                dl.number_format = c.get("fmt", "0")
                dl.number_format_is_linked = False
                dl.position = XL_LABEL_POSITION.OUTSIDE_END
                dl.font.size = Pt(12)
                dl.font.bold = True
                dl.font.color.rgb = _rgb(p.text)
            except Exception:
                pass


def _xy_chart(slide, t, c, x, y, w, h):
    """Native scatter / bubble (XyChartData / BubbleChartData) — two value axes."""
    p = t.palette
    kind = c.get("chart")
    pts = c.get("points", [])
    if kind == "bubble":
        cd = BubbleChartData()
        s = cd.add_series("S")
        for pt in pts:
            s.add_data_point(float(pt.get("x", 0)), float(pt.get("y", 0)), float(pt.get("r", 1) or 1))
        ctype = XL_CHART_TYPE.BUBBLE
    else:
        cd = XyChartData()
        s = cd.add_series("S")
        for pt in pts:
            s.add_data_point(float(pt.get("x", 0)), float(pt.get("y", 0)))
        ctype = XL_CHART_TYPE.XY_SCATTER
    gf = slide.shapes.add_chart(ctype, Inches(x), Inches(y), Inches(w), Inches(h), cd)
    chart = gf.chart
    chart.font.size = Pt(12); chart.font.name = t.fonts.body_pptx
    chart.font.color.rgb = _rgb(p.muted)
    chart.has_legend = False
    try:
        chart.has_title = False
    except Exception:
        pass
    series = chart.series[0]
    if kind == "bubble":
        try:
            series.format.fill.solid(); series.format.fill.fore_color.rgb = _rgb(p.primary)
        except Exception:
            pass
    else:
        try:
            series.format.line.fill.background()           # no connecting line
            series.marker.style = XL_MARKER_STYLE.CIRCLE
            series.marker.size = 7
            series.marker.format.fill.solid()
            series.marker.format.fill.fore_color.rgb = _rgb(p.primary)
            series.marker.format.line.color.rgb = _rgb(p.primary)
        except Exception:
            pass
    try:
        va = chart.value_axis
        va.has_major_gridlines = True
        va.major_gridlines.format.line.color.rgb = _rgb(p.border)
        va.major_gridlines.format.line.width = Pt(0.5)
    except Exception:
        pass


def _style_waterfall(chart, p, signs):
    """Invisible base series + delta coloured per point by sign (up/down/total)."""
    base = chart.series[0]
    base.format.fill.background()
    base.format.line.fill.background()
    delta = chart.series[1]
    for i, pt in enumerate(delta.points):
        sg = signs[i] if i < len(signs) else "pos"
        col = p.primary if sg == "total" else ("#16C784" if sg == "pos" else "#FF6B6B")
        pt.format.fill.solid()
        pt.format.fill.fore_color.rgb = _rgb(col)
        try:
            pt.format.line.fill.background()
        except Exception:
            pass


def _combo_secondary_axis(chart):
    """Move the 2nd (line) series onto a hand-built secondary value axis so the
    column+line combo renders with two scales — the one chart needing lxml.
    Wrapped by the caller in try/except; on any failure it stays a clustered column."""
    from lxml import etree
    C = "http://schemas.openxmlformats.org/drawingml/2006/chart"

    def q(tag):
        return qn("c:" + tag)
    cs = chart._chartSpace
    plotArea = cs.find(q("chart")).find(q("plotArea"))
    barChart = plotArea.find(q("barChart"))
    if barChart is None:
        return
    sers = barChart.findall(q("ser"))
    if len(sers) < 2:
        return
    line_ser = sers[-1]
    barChart.remove(line_ser)
    inv = line_ser.find(q("invertIfNegative"))      # invalid on a line series
    if inv is not None:
        line_ser.remove(inv)
    sec_cat, sec_val = "555000111", "555000222"
    lineChart = etree.fromstring(
        f'<c:lineChart xmlns:c="{C}"><c:grouping val="standard"/><c:varyColors val="0"/></c:lineChart>')
    lineChart.append(line_ser)
    lineChart.append(etree.fromstring(f'<c:marker val="1" xmlns:c="{C}"/>'))
    lineChart.append(etree.fromstring(f'<c:axId val="{sec_cat}" xmlns:c="{C}"/>'))
    lineChart.append(etree.fromstring(f'<c:axId val="{sec_val}" xmlns:c="{C}"/>'))
    barChart.addnext(lineChart)
    plotArea.append(etree.fromstring(
        f'<c:valAx xmlns:c="{C}"><c:axId val="{sec_val}"/><c:scaling><c:orientation val="minMax"/></c:scaling>'
        f'<c:delete val="0"/><c:axPos val="r"/><c:crossAx val="{sec_cat}"/><c:crosses val="max"/></c:valAx>'))
    plotArea.append(etree.fromstring(
        f'<c:catAx xmlns:c="{C}"><c:axId val="{sec_cat}"/><c:scaling><c:orientation val="minMax"/></c:scaling>'
        f'<c:delete val="1"/><c:axPos val="b"/><c:crossAx val="{sec_val}"/></c:catAx>'))


# --------------------------------------------------------- shape-drawn charts
def _shape_chart(slide, t, c, x, y, w, h):
    """Charts with no native XL type — drawn as native autoshapes (still editable)."""
    kind = c.get("chart")
    {"heatmap": _sc_heatmap, "dumbbell": _sc_dumbbell, "lollipop": _sc_lollipop,
     "marimekko": _sc_marimekko, "candlestick": _sc_candlestick}[kind](slide, t, c, x, y, w, h)


def _pyfmt(fmt, v):
    try:
        return (fmt or "{:.0f}").format(v)
    except Exception:
        return str(v)


def _sc_heatmap(slide, t, c, x, y, w, h):
    p = t.palette
    cols = c.get("xlabels", []); rows = c.get("ylabels", []); mat = c.get("matrix", [])
    nc = len(cols) or 1; nr = len(rows) or 1
    lx = min(1.7, w * 0.2); ty = 0.4
    cw = (w - lx) / nc; ch = (h - ty) / nr
    flat = [v for r in mat for v in r] or [0, 1]
    vmin, vmax = min(flat), max(flat); rng = (vmax - vmin) or 1
    fmt = c.get("fmt", "{:.0f}")
    for ci, cl in enumerate(cols):
        text(slide, x + lx + ci * cw, y, cw, ty, str(cl), size=10.5, color=p.muted,
             align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, font=t.fonts.body_pptx, fit=False)
    for ri in range(nr):
        text(slide, x, y + ty + ri * ch, lx - 0.1, ch, str(rows[ri]), size=10.5, color=p.muted,
             align=PP_ALIGN.RIGHT, anchor=MSO_ANCHOR.MIDDLE, font=t.fonts.body_pptx, fit=False)
        row = mat[ri] if ri < len(mat) else []
        for ci in range(nc):
            v = row[ci] if ci < len(row) else vmin
            tt = (v - vmin) / rng
            fill = heat_ramp(tt, p.dark)            # perceptual cold->hot (matches HTML)
            rect(slide, x + lx + ci * cw + 0.03, y + ty + ri * ch + 0.03, cw - 0.06, ch - 0.06,
                 fill=fill, rounded=True, radius=0.08)
            if cw > 0.5 and ch > 0.34:
                tc = "#10162B" if _lum(fill) > 0.6 else "#FFFFFF"   # contrast vs the cell
                text(slide, x + lx + ci * cw, y + ty + ri * ch, cw, ch, _pyfmt(fmt, v), size=11,
                     color=tc, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, font=t.fonts.body_pptx, fit=False)


def _sc_dumbbell(slide, t, c, x, y, w, h):
    p = t.palette
    items = c.get("items", [])
    n = len(items) or 1
    lx = min(2.2, w * 0.22)
    px0, px1 = x + lx, x + w - 0.4
    vals = [v for it in items for v in (it.get("a", 0), it.get("b", 0))] or [0, 1]
    vmin, vmax = min(vals), max(vals); rng = (vmax - vmin) or 1
    def X(v): return px0 + (v - vmin) / rng * (px1 - px0)
    row_h = h / n
    for i, it in enumerate(items):
        cy = y + row_h * i + row_h / 2
        a, b = it.get("a", 0), it.get("b", 0)
        rect(slide, X(min(a, b)), cy - 0.025, abs(X(b) - X(a)) or 0.03, 0.05,
             fill=_blend(p.muted, p.bg, 0.3), rounded=True, radius=0.5)
        _oval(slide, X(a) - 0.13, cy - 0.13, 0.26, fill=p.secondary)
        _oval(slide, X(b) - 0.13, cy - 0.13, 0.26, fill=p.primary)
        text(slide, x, cy - row_h / 2, lx - 0.14, row_h, str(it.get("label", "")), size=11.5,
             color=p.text, bold=True, align=PP_ALIGN.RIGHT, anchor=MSO_ANCHOR.MIDDLE, font=t.fonts.heading_pptx)


def _sc_lollipop(slide, t, c, x, y, w, h):
    p = t.palette
    cats = c.get("cats", []); vals = c.get("values", [])
    n = len(vals) or 1; slot = w / n
    vmax = (max(vals) * 1.15) if vals else 1
    base = y + h - 0.38
    cyc = _cyc(p); fmt = c.get("fmt", "{:.0f}")
    for i, v in enumerate(vals):
        xc = x + slot * i + slot / 2
        bh = (v / (vmax or 1)) * (h - 0.85)
        if v > 0:
            bh = max(bh, 0.08)            # min-visible stem so a tiny value never vanishes
        col = cyc[i % len(cyc)]
        rect(slide, xc - 0.02, base - bh, 0.04, max(bh, 0.02), fill=col)
        _oval(slide, xc - 0.16, base - bh - 0.16, 0.32, fill=col)
        text(slide, xc - slot / 2, base - bh - 0.56, slot, 0.32, _pyfmt(fmt, v), size=12,
             color=p.text, bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE,
             font=t.fonts.heading_pptx, fit=False)
        if i < len(cats):
            text(slide, xc - slot / 2, base + 0.05, slot, 0.3, str(cats[i]), size=11, color=p.muted,
                 align=PP_ALIGN.CENTER, font=t.fonts.body_pptx, fit=False)


def _sc_marimekko(slide, t, c, x, y, w, h):
    p = t.palette
    cats = c.get("cats", []); weights = c.get("weights", []); series = c.get("series", [])
    nc = len(cats) or 1; total_w = sum(weights) or 1
    gap = 0.05; usable = w - gap * (nc - 1)
    base = y + h - 0.35; plot_h = h - 0.6
    cyc = _cyc(p); xc = x
    for i in range(nc):
        cw = usable * ((weights[i] if i < len(weights) else 1) / total_w)
        seg_total = sum((s.get("values", [])[i] if i < len(s.get("values", [])) else 0) for s in series) or 1
        yc = base
        for si, s in enumerate(series):
            v = s.get("values", [])[i] if i < len(s.get("values", [])) else 0
            sh = (v / seg_total) * plot_h
            yc -= sh
            col = s.get("color") or cyc[si % len(cyc)]
            rect(slide, xc, yc, cw, max(sh, 0.01), fill=col)
            if sh > 0.32 and cw > 0.7:
                text(slide, xc, yc, cw, sh, f"{v/seg_total*100:.0f}%", size=10.5, color="#FFFFFF",
                     align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, font=t.fonts.body_pptx, fit=False)
        text(slide, xc, base + 0.05, cw, 0.3, str(cats[i]), size=10.5, color=p.text,
             align=PP_ALIGN.CENTER, font=t.fonts.body_pptx, fit=False)
        xc += cw + gap


def _sc_candlestick(slide, t, c, x, y, w, h):
    p = t.palette
    cats = c.get("cats", []); ohlc = c.get("ohlc", [])
    if not ohlc:
        return
    his = [max(o["o"], o["h"], o["l"], o["c"]) for o in ohlc]
    los = [min(o["o"], o["h"], o["l"], o["c"]) for o in ohlc]
    vmax = max(his) * 1.02; vmin = min(los) * 0.98; rng = (vmax - vmin) or 1
    plot_h = h - 0.35
    def Y(v): return y + (1 - (v - vmin) / rng) * plot_h
    n = len(ohlc); slot = w / n; bw = slot * 0.5
    for i, o in enumerate(ohlc):
        oo, hh, ll, cc = o["o"], o["h"], o["l"], o["c"]
        col = "#16C784" if cc >= oo else "#FF6B6B"
        xc = x + slot * i + slot / 2
        rect(slide, xc - 0.01, Y(max(oo, hh, ll, cc)), 0.02,
             max(Y(min(oo, hh, ll, cc)) - Y(max(oo, hh, ll, cc)), 0.02), fill=col)
        top = Y(max(oo, cc)); bot = Y(min(oo, cc))
        rect(slide, xc - bw / 2, top, bw, max(bot - top, 0.03), fill=col)
        if i < len(cats):
            text(slide, xc - slot / 2, y + h - 0.3, slot, 0.28, str(cats[i]), size=10, color=p.muted,
                 align=PP_ALIGN.CENTER, font=t.fonts.body_pptx, fit=False)


# ----------------------------------------------------- dashboard / table / gantt
def _sparkline(slide, t, values, x, y, w, h, *, kind="line"):
    """A tiny editable trend inside a dashboard tile: native mini LINE chart, or
    thin rects for bars. Never its own slide."""
    p = t.palette
    vals = [float(v) for v in values if isinstance(v, (int, float))]
    if not vals:
        return
    if kind == "bar":
        vmin, vmax = min(vals), max(vals); rng = (vmax - vmin) or 1
        n = len(vals); bw = w / n * 0.7
        for i, v in enumerate(vals):
            bh = max(0.04, (v - vmin) / rng * h)
            rect(slide, x + i * (w / n), y + h - bh, bw, bh,
                 fill=p.primary if i == n - 1 else _blend(p.primary, p.bg, 0.45),
                 rounded=True, radius=0.2)
        return
    try:
        cd = CategoryChartData()
        cd.categories = [""] * len(vals)
        cd.add_series("s", vals)
        gf = slide.shapes.add_chart(XL_CHART_TYPE.LINE, Inches(x), Inches(y), Inches(w), Inches(h), cd)
        ch = gf.chart
        ch.has_legend = False
        try:
            ch.has_title = False
        except Exception:
            pass
        s0 = ch.series[0]
        s0.format.line.color.rgb = _rgb(p.primary)
        s0.format.line.width = Pt(1.75)
        for ax in (ch.category_axis, ch.value_axis):
            try:
                ax.visible = False
                ax.has_major_gridlines = False
            except Exception:
                pass
    except Exception:
        pass


def _dashboard(slide, t, sl, idx, total):
    p = t.palette
    _bg(slide, t)
    _head(slide, t, sl)
    tiles = sl.get("tiles", [])
    n = len(tiles) or 1
    cols = n if n <= 2 else (2 if n == 4 else 3)
    rows = -(-n // cols)
    gap = 0.28
    cw = (CW - gap * (cols - 1)) / cols
    y0 = MY + 1.7
    ch = (SH - y0 - 0.55 - gap * (rows - 1)) / rows
    for i, it in enumerate(tiles):
        r, c = divmod(i, cols)
        x = MX + c * (cw + gap); y = y0 + r * (ch + gap)
        rect(slide, x, y, cw, ch, fill=p.surface, line=p.border, rounded=True, radius=0.06)
        text(slide, x + 0.3, y + 0.26, cw - 0.6, 0.34, it.get("label", ""), size=12.5,
             color=p.muted, upper=True, font=t.fonts.body_pptx, fit=False)
        text(slide, x + 0.3, y + 0.6, cw - 1.35, 0.8, str(it.get("value", "")), size=30,
             color=p.primary, bold=True, font=t.fonts.heading_pptx, anchor=MSO_ANCHOR.MIDDLE)
        if it.get("delta"):
            up = it.get("up", True)
            bw = 1.0
            chip = rect(slide, x + cw - bw - 0.3, y + 0.72, bw, 0.36,
                        fill=_blend(p.bg, "#16C784" if up else "#FF5C5C", 0.22), rounded=True, radius=0.5)
            text(slide, x + cw - bw - 0.3, y + 0.72, bw, 0.36,
                 ("▲ " if up else "▼ ") + str(it.get("delta")), size=11,
                 color="#16C784" if up else "#FF5C5C", bold=True, align=PP_ALIGN.CENTER,
                 anchor=MSO_ANCHOR.MIDDLE, font=t.fonts.body_pptx, fit=False)
        if it.get("spark"):
            _sparkline(slide, t, it["spark"], x + 0.3, y + ch - 0.98, cw - 0.6, 0.62,
                       kind=it.get("kind", "line"))
        if it.get("target"):
            text(slide, x + 0.3, y + ch - 0.32, cw - 0.6, 0.26, "Target: " + str(it["target"]),
                 size=10.5, color=p.muted, font=t.fonts.body_pptx, fit=False)
    _caption(slide, t, sl)


def _table(slide, t, sl, idx, total):
    p = t.palette
    _bg(slide, t)
    _head(slide, t, sl)
    raw_cols = sl.get("columns", [])
    cols = [c if isinstance(c, dict) else {"label": c, "align": "left"} for c in raw_cols]
    rows = sl.get("rows", [])
    emph = {(e.get("r"), e.get("c")): e.get("style") for e in sl.get("emphasis", []) if isinstance(e, dict)}
    ncols = len(cols) or 1
    nrows = len(rows) + 1
    y0 = MY + 1.55
    tbl_h = SH - y0 - 0.5
    gx = slide.shapes.add_table(nrows, ncols, Inches(MX), Inches(y0), Inches(CW), Inches(tbl_h)).table
    each = CW / ncols
    for c in range(ncols):
        gx.columns[c].width = Inches(each)
    rh = Inches(tbl_h / nrows)
    for r in range(nrows):
        gx.rows[r].height = rh
    al_map = {"left": PP_ALIGN.LEFT, "center": PP_ALIGN.CENTER, "right": PP_ALIGN.RIGHT}
    for c, col in enumerate(cols):
        cell = gx.cell(0, c)
        _cell_fill(cell, p.surface2)
        _cell_text(cell, str(col.get("label", "")), size=13.5, bold=True, color=p.text,
                   font=t.fonts.heading_pptx, align=al_map.get(col.get("align", "left"), PP_ALIGN.LEFT))
    cmap = {"good": "#16C784", "bad": "#FF5C5C", "accent": p.primary, "strong": p.text}
    for r, row in enumerate(rows, 1):
        base = p.surface if r % 2 else p.surface2
        for c in range(ncols):
            cell = gx.cell(r, c)
            val = row[c] if c < len(row) else ""
            st = emph.get((r - 1, c))
            _cell_fill(cell, _blend(base, p.primary, 0.10) if st == "accent" else base)
            color = cmap.get(st, p.text if c == 0 else p.muted)
            _cell_text(cell, str(val), size=12, bold=(st in ("strong", "good", "bad", "accent") or c == 0),
                       color=color, font=t.fonts.body_pptx,
                       align=al_map.get(cols[c].get("align", "left"), PP_ALIGN.LEFT))
    _caption(slide, t, sl)


def _gantt(slide, t, sl, idx, total):
    import datetime as _dt
    p = t.palette
    _bg(slide, t)
    _head(slide, t, sl)
    tasks = sl.get("tasks", [])[:8]
    n = len(tasks) or 1
    scale = sl.get("scale", {}) or {}

    def od(v):
        s = str(v).strip()
        for fmt in ("%Y-%m-%d", "%Y-%m", "%Y/%m/%d", "%Y"):
            try:
                return _dt.datetime.strptime(s, fmt).date().toordinal()
            except ValueError:
                continue
        return None
    starts = [od(tk.get("start")) for tk in tasks]
    ends = [od(tk.get("end")) for tk in tasks]
    good = [v for v in starts + ends + [od(scale.get("start")), od(scale.get("end"))] if v]
    use = len(good) >= 2
    s0 = od(scale.get("start")) or (min(good) if good else 0)
    s1 = od(scale.get("end")) or (max(good) if good else 1)
    span = max(1, s1 - s0)
    gutter = 2.2
    y0 = MY + 1.78
    header = 0.42
    plot_x = MX + gutter
    plot_w = CW - gutter
    hh = SH - y0 - 0.62
    rowh = min(0.62, (hh - header) / n)

    def X(o):
        return plot_x + max(0, min(1, (o - s0) / span)) * plot_w
    if use:
        d0 = _dt.date.fromordinal(s0); y_, m_ = d0.year, d0.month
        for _ in range(12):
            o = _dt.date(y_, m_, 1).toordinal()
            if o > s1:
                break
            if o >= s0:
                gxx = X(o)
                rect(slide, gxx, y0 + header, 0.012, hh - header, fill=_blend(p.bg, p.primary, 0.5))
                text(slide, gxx - 0.4, y0, 0.8, 0.3, _dt.date(y_, m_, 1).strftime("%b"), size=10,
                     color=p.muted, align=PP_ALIGN.CENTER, font=t.fonts.body_pptx, fit=False)
            m_ += 1
            if m_ > 12:
                m_ = 1; y_ += 1
    for i, tk in enumerate(tasks):
        ty = y0 + header + i * rowh
        cy = ty + rowh / 2
        text(slide, MX, ty, gutter - 0.12, rowh, str(tk.get("label", "")), size=11, color=p.text,
             bold=True, align=PP_ALIGN.RIGHT, anchor=MSO_ANCHOR.MIDDLE, font=t.fonts.heading_pptx)
        os_ = starts[i] if use and starts[i] else (s0 + span * i / max(n, 1))
        oe_ = ends[i] if use and ends[i] else (os_ + span / max(n, 1))
        if tk.get("milestone") or oe_ <= os_:
            mx = X(os_)
            dm = slide.shapes.add_shape(MSO_SHAPE.DIAMOND, Inches(mx - 0.12), Inches(cy - 0.12),
                                        Inches(0.24), Inches(0.24))
            dm.shadow.inherit = False
            _solid(dm, p.secondary); _no_line(dm)
        else:
            x0 = X(os_); x1 = X(oe_)
            bar = rect(slide, x0, ty + 0.08, max(0.12, x1 - x0), rowh - 0.18, rounded=True, radius=0.4)
            col = tk.get("color")
            if isinstance(col, str) and col.startswith("#"):
                _solid(bar, col)
            else:
                _gradient(bar, p.primary, p.secondary, angle=0)
    _caption(slide, t, sl)


def _pricing(slide, t, sl, idx, total):
    p = t.palette
    _bg(slide, t)
    _head(slide, t, sl)
    plans = sl.get("plans", [])
    n = len(plans)
    gap = 0.3
    cw = (CW - gap * (n - 1)) / n
    y = MY + 1.65
    ch = SH - y - 0.55
    for i, pl in enumerate(plans):
        x = MX + i * (cw + gap)
        feat = pl.get("featured")
        rect(slide, x, y, cw, ch, fill=p.surface,
             line=p.primary if feat else p.border, line_w=2.0 if feat else 1.0,
             rounded=True, radius=0.05)
        if feat:
            bw = 1.7
            rect(slide, x + cw / 2 - bw / 2, y - 0.18, bw, 0.38,
                 fill=p.primary, rounded=True, radius=0.5)
            text(slide, x + cw / 2 - bw / 2, y - 0.18, bw, 0.38, "MOST POPULAR",
                 size=9.5, color="#FFFFFF", bold=True, align=PP_ALIGN.CENTER,
                 anchor=MSO_ANCHOR.MIDDLE, font=t.fonts.body_pptx)
        text(slide, x + 0.32, y + 0.34, cw - 0.64, 0.4, pl.get("name", ""),
             size=18, color=p.text, bold=True, font=t.fonts.heading_pptx)
        text(slide, x + 0.32, y + 0.78, cw - 0.64, 0.7, [
            (pl.get("price", ""), {"size": 40, "bold": True, "color": p.primary,
                                   "font": t.fonts.heading_pptx})], anchor=MSO_ANCHOR.MIDDLE)
        text(slide, x + 0.32, y + 1.5, cw - 0.64, 0.3, pl.get("period", ""),
             size=12.5, color=p.muted, font=t.fonts.body_pptx)
        feats = pl.get("features", [])
        paras = [(f"✓  {f}", {"size": 13, "color": p.text, "space_after": 8,
                                   "line_spacing": 1.2}) for f in feats]
        text(slide, x + 0.32, y + 2.0, cw - 0.64, ch - 2.7, paras, font=t.fonts.body_pptx)
        # cta button
        bh = 0.5
        btn = rect(slide, x + 0.32, y + ch - bh - 0.3, cw - 0.64, bh,
                   fill=p.primary if feat else None,
                   line=None if feat else p.border, rounded=True, radius=0.3)
        text(slide, x + 0.32, y + ch - bh - 0.3, cw - 0.64, bh, pl.get("cta", ""),
             size=13.5, color="#FFFFFF" if feat else p.text, bold=True,
             align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, font=t.fonts.body_pptx)


def _quote(slide, t, sl, idx, total):
    p = t.palette
    _bg(slide, t, feature=True)
    text(slide, MX, 1.4, 2.0, 1.2, "“", size=120, color=p.primary, bold=True,
         font=t.fonts.heading_pptx)
    text(slide, MX, 2.7, CW * 0.82, 2.6, sl.get("quote", ""), size=36, color=p.text,
         bold=True, font=t.fonts.heading_pptx, line_spacing=1.25)
    text(slide, MX, SH - 1.4, CW, 0.5, sl.get("attribution", ""), size=17,
         color=p.muted, font=t.fonts.body_pptx)


def _cta(slide, t, sl, idx, total):
    p = t.palette
    _bg(slide, t, feature=True)
    _kicker(slide, t, sl.get("kicker", ""), y=2.0, center=True)
    text(slide, MX, 2.4, CW, 1.7, sl.get("title", ""), size=50, color=p.text,
         bold=True, font=t.fonts.heading_pptx, align=PP_ALIGN.CENTER, line_spacing=1.02)
    text(slide, MX + CW * 0.09, 4.2, CW * 0.82, 1.35, sl.get("subtitle", ""), size=19,
         color=p.muted, align=PP_ALIGN.CENTER, font=t.fonts.body_pptx, line_spacing=1.35)
    if sl.get("button"):
        bw, bh = 4.2, 0.66
        bx = MX + CW / 2 - bw / 2
        btn = rect(slide, bx, 5.4, bw, bh, rounded=True, radius=0.3)
        _gradient(btn, p.primary, p.secondary, angle=0)
        text(slide, bx, 5.4, bw, bh, sl.get("button"), size=17, color="#FFFFFF",
             bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE,
             font=t.fonts.body_pptx)


def _oval(slide, x, y, d, fill=None, line=None, line_w=2.0):
    shp = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x), Inches(y), Inches(d), Inches(d))
    shp.shadow.inherit = False
    if fill is None:
        shp.fill.background()
    else:
        _solid(shp, fill)
    if line is None:
        _no_line(shp)
    else:
        shp.line.color.rgb = _rgb(line); shp.line.width = Pt(line_w)
    return shp


def _timeline(slide, t, sl, idx, total):
    p = t.palette
    _bg(slide, t)
    _head(slide, t, sl)
    events = sl.get("events", [])
    n = len(events) or 1
    gap = 0.26
    cw = (CW - gap * (n - 1)) / n
    line_y = MY + 2.16
    rect(slide, MX + cw / 2, line_y, CW - cw, 0.035, fill=_blend(p.bg, p.primary, 0.55))
    card_y = line_y + 0.5
    ch = SH - card_y - 0.6
    for i, e in enumerate(events):
        x = MX + i * (cw + gap)
        text(slide, x, MY + 1.66, cw, 0.4, e.get("date", ""), size=14, color=p.primary,
             bold=True, align=PP_ALIGN.CENTER, font=t.fonts.heading_pptx)
        _oval(slide, x + cw / 2 - 0.1, line_y - 0.085, 0.2, fill=p.primary)
        rect(slide, x, card_y, cw, ch, fill=p.surface, line=p.border, rounded=True, radius=0.08)
        text(slide, x + 0.26, card_y + 0.22, cw - 0.52, 0.66, e.get("title", ""), size=15.5,
             color=p.text, bold=True, font=t.fonts.heading_pptx, line_spacing=1.1)
        if e.get("body"):
            text(slide, x + 0.26, card_y + 0.94, cw - 0.52, ch - 1.1, e.get("body"), size=12,
                 color=p.muted, font=t.fonts.body_pptx, line_spacing=1.32)


def _funnel(slide, t, sl, idx, total):
    p = t.palette
    _bg(slide, t)
    _head(slide, t, sl)
    stages = sl.get("stages", [])
    n = len(stages) or 1
    top = MY + 1.95
    gap = 0.16
    bh = min((SH - top - 0.6 - gap * (n - 1)) / n, 1.05)
    for i, st in enumerate(stages):
        frac = 1 - i * (0.5 / (n - 1)) if n > 1 else 1.0
        bw = CW * frac
        x = MX + (CW - bw) / 2
        y = top + i * (bh + gap)
        shp = rect(slide, x, y, bw, bh, rounded=True, radius=0.16)
        _gradient(shp, _blend(p.primary, p.bg, i * 0.10), _blend(p.secondary, p.bg, i * 0.10), angle=0)
        runs = [(st.get("label", ""), {"size": 16, "bold": True, "color": "#FFFFFF",
                                       "font": t.fonts.heading_pptx, "line_spacing": 1.1})]
        if st.get("caption"):
            runs.append((st.get("caption", ""), {"size": 11.5, "color": "#FFFFFF", "line_spacing": 1.1}))
        text(slide, x + 0.32, y, bw * 0.62, bh, runs, anchor=MSO_ANCHOR.MIDDLE, font=t.fonts.body_pptx)
        val = st.get("value", "")
        if val not in (None, ""):
            text(slide, x + bw - 2.1, y, 1.8, bh, str(val), size=22, bold=True, color="#FFFFFF",
                 align=PP_ALIGN.RIGHT, anchor=MSO_ANCHOR.MIDDLE, font=t.fonts.heading_pptx)


def _pyramid(slide, t, sl, idx, total):
    p = t.palette
    _bg(slide, t)
    _head(slide, t, sl)
    layers = sl.get("layers", [])
    n = len(layers) or 1
    top = MY + 1.95
    gap = 0.12
    bh = min((SH - top - 0.6 - gap * (n - 1)) / n, 1.05)
    for i, ly in enumerate(layers):
        frac = 0.42 + i * (0.54 / (n - 1)) if n > 1 else 0.8
        bw = CW * frac
        x = MX + (CW - bw) / 2
        y = top + i * (bh + gap)
        shp = rect(slide, x, y, bw, bh, rounded=True, radius=0.14)
        _gradient(shp, _blend(p.primary, p.bg, i * 0.10), _blend(p.secondary, p.bg, i * 0.10), angle=45)
        runs = [(ly.get("title", ""), {"size": 16, "bold": True, "color": "#FFFFFF",
                                       "font": t.fonts.heading_pptx, "line_spacing": 1.1})]
        if ly.get("body"):
            runs.append((ly.get("body", ""), {"size": 11.5, "color": "#FFFFFF", "line_spacing": 1.2}))
        text(slide, x + 0.3, y, bw - 0.6, bh, runs, align=PP_ALIGN.CENTER,
             anchor=MSO_ANCHOR.MIDDLE, font=t.fonts.body_pptx)


def _diagram(slide, t, sl, idx, total):
    """Conceptual graphic — dispatches to the native-autoshape builders in
    diagrams_pptx (imported lazily to avoid an import cycle)."""
    _bg(slide, t)
    _head(slide, t, sl)
    from . import diagrams_pptx
    y0 = MY + 1.78
    h = SH - y0 - 0.62
    diagrams_pptx.render(sl.get("diagram", ""), slide, t, sl.content, MX, y0, CW, h)
    _caption(slide, t, sl)


def _cycle(slide, t, sl, idx, total):
    import math
    p = t.palette
    _bg(slide, t)
    _head(slide, t, sl)
    steps = sl.get("steps", [])
    n = len(steps) or 1
    area_top = MY + 1.95
    cy = area_top + (SH - area_top - 0.6) / 2
    cx = SW / 2
    rx, ry = CW * 0.33, (SH - area_top - 0.6) / 2 - 0.45
    node = 1.45
    # faint loop ring behind the nodes
    ring = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(cx - rx), Inches(cy - ry),
                                  Inches(rx * 2), Inches(ry * 2))
    ring.shadow.inherit = False
    ring.fill.background()
    ring.line.color.rgb = _rgb(_blend(p.bg, p.primary, 0.4))
    ring.line.width = Pt(1.5)
    for i in range(n):
        a = math.radians(-90 + i * 360 / n)
        x, y = cx + rx * math.cos(a), cy + ry * math.sin(a)
        _oval(slide, x - node / 2, y - node / 2, node,
              fill=_blend(p.bg, p.primary, 0.16), line=p.primary, line_w=2.25)
        text(slide, x - node / 2, y - node / 2 - 0.12, node, node, str(i + 1), size=22,
             bold=True, color=p.primary, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE,
             font=t.fonts.heading_pptx)
        text(slide, x - 1.15, y + node / 2 - 0.34, 2.3, 0.7, steps[i].get("title", ""), size=12.5,
             bold=True, color=p.text, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE,
             font=t.fonts.heading_pptx, line_spacing=1.05)


_BUILDERS = {
    "cover": _cover, "section": _section, "agenda": _agenda, "kpi": _kpi,
    "stat": _stat, "bento": _bento, "comparison": _comparison, "process": _process,
    "timeline": _timeline, "funnel": _funnel, "pyramid": _pyramid, "cycle": _cycle,
    "diagram": _diagram, "dashboard": _dashboard, "table": _table, "gantt": _gantt,
    "split": _split, "chart": _chart, "pricing": _pricing, "quote": _quote, "cta": _cta,
}


def render_pptx(deck: Deck, theme: Theme, out_path: str, asset_dir=None) -> str:
    """Native, fully-editable .pptx. Honours deck.format (16:9 or 4:3; the social
    formats fall back to 16:9 so the height-tuned native builders stay correct)."""
    from . import formats
    pw, ph = formats.pptx_size(getattr(deck, "format", "wide"))
    with _DIM_LOCK:                      # builders read module-level SW/CW
        global SW, CW
        _sw, _cw = SW, CW
        SW, CW = pw, pw - 2 * MX
        try:
            return _render_pptx_inner(deck, theme, out_path, asset_dir, pw, ph)
        finally:
            SW, CW = _sw, _cw


def _render_pptx_inner(deck, theme, out_path, asset_dir, pw, ph) -> str:
    from .media import resolve as _resolve_img
    prs = Presentation()
    prs.slide_width = Inches(pw)
    prs.slide_height = Inches(ph)
    blank = prs.slide_layouts[6]
    total = len(deck.slides)
    for idx, sl in enumerate(deck.slides, 1):
        slide = prs.slides.add_slide(blank)
        # background image (drawn by _bg via this render-scoped context, behind content)
        _BGCTX.clear()
        bg_src = getattr(sl, "bg_image", "")
        if bg_src:
            local = _resolve_img(bg_src, asset_dir)
            if local:
                _BGCTX["img"] = local
                _BGCTX["scrim"] = float(getattr(sl, "bg_scrim", 0) or 0)
        builder = _BUILDERS.get(sl.archetype)
        if builder:
            builder(slide, theme, sl, idx, total)
        else:
            _bg(slide, theme)
            _head(slide, theme, sl)
        _BGCTX.clear()
        # placed images (foreground, on top of content)
        for m in (getattr(sl, "media", None) or []):
            if not isinstance(m, dict):
                continue
            local = _resolve_img(m.get("src", ""), asset_dir)
            if not local:
                continue
            try:
                x = max(0.0, min(1.0, float(m.get("x", 0.1)))) * SW
                y = max(0.0, min(1.0, float(m.get("y", 0.1)))) * SH
                w = max(0.02, min(1.0, float(m.get("w", 0.3)))) * SW
                h = max(0.02, min(1.0, float(m.get("h", 0.3)))) * SH
                slide.shapes.add_picture(local, Inches(x), Inches(y), Inches(w), Inches(h))
            except Exception:  # noqa: BLE001
                pass
        if sl.archetype not in ("cover", "cta"):
            _pagenum(slide, theme, idx, total)
        if sl.notes:
            slide.notes_slide.notes_text_frame.text = sl.notes
    prs.save(out_path)
    return out_path
