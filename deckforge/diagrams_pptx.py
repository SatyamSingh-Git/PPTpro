"""
Editable-PPTX renderers for the `diagram` archetype — the moat half.

Mirrors diagrams_html, but instead of SVG draws NATIVE PowerPoint autoshapes
(chevrons, gears, diamonds, trapezoids, ovals, rounded rects). Everything stays
fully editable in PowerPoint — recolour a gear, drag a node, retype a label —
which is exactly what Gamma's flattened export cannot do.

Each builder fills a content box (x, y, w, h, in inches) handed in by
pptx_render._diagram. Geometry is pragmatic: clean, recognizable, on-theme — it
need not pixel-match the SVG, only read as the same diagram and edit cleanly.
"""
from __future__ import annotations

import math

from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR
from pptx.util import Inches, Pt, Emu

from .diagram_kit import cycle, items_of, on as _on, mix as _mix
from .diagrams_html import resolve
from .theme import Theme

EMU_IN = 914400


def _lazy():
    """Pull the low-level shape helpers from pptx_render at call time (avoids an
    import cycle: pptx_render imports this module lazily inside _diagram)."""
    from . import pptx_render as P
    return P


# ----------------------------------------------------------------- primitives
def _auto(slide, shape, x, y, w, h, *, fill=None, line=None, line_w=1.5,
         rotation=0.0, adj=None):
    shp = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(max(w, 0.02)),
                                 Inches(max(h, 0.02)))
    shp.shadow.inherit = False
    if rotation:
        shp.rotation = rotation
    if adj is not None:
        try:
            shp.adjustments[0] = adj
        except Exception:
            pass
    P = _lazy()
    if fill is None:
        shp.fill.background()
    else:
        P._solid(shp, fill)
    if line is None:
        shp.line.fill.background()
    else:
        shp.line.color.rgb = P._rgb(line)
        shp.line.width = Pt(line_w)
    return shp


def _label(slide, t, cx, cy, w, h, runs, *, size=13, color=None, bold=True,
           align=None, anchor=MSO_ANCHOR.MIDDLE, font=None):
    """Centred text block, (cx,cy) is the CENTRE."""
    P = _lazy()
    from pptx.enum.text import PP_ALIGN
    color = color or t.palette.text
    font = font or t.fonts.heading_pptx
    P.text(slide, cx - w / 2, cy - h / 2, w, h, runs, size=size, color=color,
           bold=bold, align=align or PP_ALIGN.CENTER, anchor=anchor, font=font,
           line_spacing=1.08)


def _alpha_fill(shp, hex_color, alpha):
    """Apply a solid fill at a given alpha (0..1) via the OOXML alpha element."""
    from pptx.oxml.ns import qn
    P = _lazy()
    shp.fill.solid()
    shp.fill.fore_color.rgb = P._rgb(hex_color)
    sf = shp.fill._xPr.find(qn('a:solidFill'))
    if sf is not None:
        srgb = sf.find(qn('a:srgbClr'))
        if srgb is not None:
            a = srgb.makeelement(qn('a:alpha'), {'val': str(int(alpha * 100000))})
            srgb.append(a)


# ===================================================================== builders
def _seq_positions(n, x, w):
    """N centre-x positions across a content box of width w (inches)."""
    if n <= 1:
        return [x + w / 2]
    pad = w * 0.04
    return [x + pad + (w - 2 * pad) * i / (n - 1) for i in range(n)]


def road(slide, t, items, x, y, w, h):
    n = len(items) or 1
    cc = cycle(t)
    xs = _seq_positions(n, x, w)
    midy = y + h / 2
    nr = 0.62
    P = _lazy()
    # connecting wavy line via straight segments between alternating heights
    pts = [(xs[i], midy + (-0.7 if i % 2 == 0 else 0.7)) for i in range(n)]
    for i in range(n - 1):
        P.rect(slide, pts[i][0], (pts[i][1] + pts[i + 1][1]) / 2, abs(pts[i + 1][0] - pts[i][0]) or 0.02,
               0.03, fill=_mix(t.palette.primary, t.palette.bg, 0.4))
    for i, (cx, cy) in enumerate(pts):
        col = cc[i % len(cc)]
        c = _auto(slide, MSO_SHAPE.OVAL, cx - nr / 2, cy - nr / 2, nr, nr, fill=col)
        _label(slide, t, cx, cy, nr, nr, str(i + 1), size=18, color=_on(col))
        ly = cy + (0.7 if i % 2 else -0.85)
        _label(slide, t, cx, ly, 2.2, 0.7, [
            (items[i].get("label", ""), {"size": 13, "bold": True, "color": t.palette.text}),
            (items[i].get("body", ""), {"size": 10.5, "bold": False, "color": t.palette.muted})],
            anchor=MSO_ANCHOR.MIDDLE)


def arrows(slide, t, items, x, y, w, h):
    n = len(items) or 1
    cc = cycle(t)
    gap = 0.12
    bw = (w - gap * (n - 1)) / n
    bh = min(1.7, h * 0.6)
    by = y + (h - bh) / 2
    for i in range(n):
        bx = x + i * (bw + gap)
        col = cc[i % len(cc)]
        _auto(slide, MSO_SHAPE.CHEVRON, bx, by, bw, bh, fill=col, adj=0.5)
        _label(slide, t, bx + bw / 2 + 0.1, by + bh / 2, bw * 0.7, bh * 0.8,
               items[i].get("label", ""), size=14, color=_on(col))


def arrow_bars(slide, t, items, x, y, w, h):
    n = len(items) or 1
    cc = cycle(t)
    gap = 0.16
    bh = min(0.8, (h - gap * (n - 1)) / n)
    full = w - 1.6
    P = _lazy()
    for i in range(n):
        by = y + i * (bh + gap)
        frac = 0.42 + 0.58 * (i / (n - 1) if n > 1 else 1)
        bw = full * frac
        col = cc[i % len(cc)]
        _auto(slide, MSO_SHAPE.PENTAGON, x, by, bw, bh, fill=col, adj=0.5)
        from pptx.enum.text import PP_ALIGN
        P.text(slide, x + 0.2, by, bw - 0.5, bh, items[i].get("label", ""), size=14,
               color=_on(col), bold=True, anchor=MSO_ANCHOR.MIDDLE, font=t.fonts.heading_pptx)
        val = items[i].get("value", "")
        if val not in (None, ""):
            P.text(slide, x + bw + 0.12, by, 1.3, bh, str(val), size=15, color=col,
                   bold=True, anchor=MSO_ANCHOR.MIDDLE, font=t.fonts.heading_pptx)


def steps(slide, t, items, x, y, w, h):
    n = len(items) or 1
    cc = cycle(t)
    gap = w / n
    bw = gap * 0.82
    base = y + h
    P = _lazy()
    for i in range(n):
        bx = x + i * gap
        bh = (0.3 + 0.7 * (i / (n - 1) if n > 1 else 1)) * h
        col = cc[i % len(cc)]
        _auto(slide, MSO_SHAPE.ROUNDED_RECTANGLE, bx, base - bh, bw, bh, fill=col, adj=0.06)
        _label(slide, t, bx + bw / 2, base - bh + 0.34, bw, 0.5,
               items[i].get("label", ""), size=12.5, color=_on(col))


def chain(slide, t, items, x, y, w, h):
    n = len(items) or 1
    cc = cycle(t)
    xs = _seq_positions(n, x, w)
    midy = y + h / 2
    r = min(1.3, (xs[1] - xs[0]) * 1.05 if n > 1 else 1.3)
    for i, cx in enumerate(xs):
        col = cc[i % len(cc)]
        _auto(slide, MSO_SHAPE.DONUT, cx - r / 2, midy - r / 2, r, r, fill=col, adj=0.18)
        _label(slide, t, cx, midy + (0.95 if i % 2 else -0.95), 1.9, 0.6, [
            (items[i].get("label", ""), {"size": 12.5, "bold": True, "color": t.palette.text})])


def bubbles(slide, t, items, x, y, w, h):
    n = len(items) or 1
    cc = cycle(t)
    xs = _seq_positions(n, x, w)
    midy = y + h / 2
    rmax, rmin = 1.7, 0.95
    for i, cx in enumerate(xs):
        r = rmax - (rmax - rmin) * (i / (n - 1) if n > 1 else 0)
        col = cc[i % len(cc)]
        shp = _auto(slide, MSO_SHAPE.OVAL, cx - r / 2, midy - r / 2, r, r, line=col, line_w=2)
        _alpha_fill(shp, col, 0.2)
        _label(slide, t, cx, midy, r, 0.5, items[i].get("label", ""), size=12.5,
               color=t.palette.text)


def cluster(slide, t, items, x, y, w, h):
    n = len(items) or 1
    cc = cycle(t)
    cx, cy = x + w / 2, y + h / 2
    rx, ry = w * 0.32, h * 0.36
    r = 1.05
    P = _lazy()
    pos = [(cx + rx * math.cos(math.radians(-90 + i * 360 / n)),
            cy + ry * math.sin(math.radians(-90 + i * 360 / n))) for i in range(n)]
    rad = r / 2
    for (px, py) in pos:                              # links stop at the circle edge
        dx, dy = px - cx, py - cy
        dist = math.hypot(dx, dy) or 1.0
        ex, ey = px - dx / dist * (rad + 0.04), py - dy / dist * (rad + 0.04)
        _connector(slide, t, cx, cy, ex, ey)
    for i, (px, py) in enumerate(pos):
        col = cc[i % len(cc)]
        shp = _auto(slide, MSO_SHAPE.OVAL, px - r / 2, py - r / 2, r, r, line=col, line_w=2)
        _alpha_fill(shp, col, 0.18)
        _label(slide, t, px, py, r * 0.92, r * 0.7, items[i].get("label", ""), size=11.5,
               color=t.palette.text)


def pillars(slide, t, items, x, y, w, h):
    n = len(items) or 1
    cc = cycle(t)
    gap = 0.18
    cw = (w - gap * (n - 1)) / n
    top = y + 0.28
    ph = h - 0.7
    P = _lazy()
    P.rect(slide, x - 0.1, y, w + 0.2, 0.18, fill=t.palette.primary, rounded=True, radius=0.4)  # pediment
    for i in range(n):
        bx = x + i * (cw + gap)
        col = cc[i % len(cc)]
        shp = _auto(slide, MSO_SHAPE.ROUNDED_RECTANGLE, bx, top, cw, ph, line=col, line_w=2, adj=0.04)
        _alpha_fill(shp, col, 0.16)
        _label(slide, t, bx + cw / 2, top + ph / 2, cw - 0.2, ph - 0.4,
               items[i].get("label", ""), size=13, color=t.palette.text)
    P.rect(slide, x - 0.16, y + h - 0.18, w + 0.32, 0.18, fill=t.palette.primary, rounded=True, radius=0.4)  # base


def concentric(slide, t, items, x, y, w, h):
    n = len(items) or 1
    cc = cycle(t)
    diamond = (str(items and items[0].get("_shape", "")) == "diamond")
    cx, cy = x + h / 2 + 0.2, y + h / 2
    rmax = h * 0.92
    shape = MSO_SHAPE.DIAMOND if diamond else MSO_SHAPE.OVAL
    for i in range(n):
        d = rmax * (1 - i / n)
        col = cc[i % len(cc)]
        shp = _auto(slide, shape, cx - d / 2, cy - d / 2, d, d, line=col, line_w=2)
        _alpha_fill(shp, col, 0.18 + 0.08 * i)
    _callouts(slide, t, items, x + w * 0.5, y, w * 0.5, h, cc)


def bullseye(slide, t, items, x, y, w, h):
    n = len(items) or 1
    cc = cycle(t)
    cx, cy = x + h / 2 + 0.2, y + h / 2
    rmax = h * 0.96
    for i in range(n):
        d = rmax * (1 - i / n)
        col = cc[(n - 1 - i) % len(cc)]
        shp = _auto(slide, MSO_SHAPE.OVAL, cx - d / 2, cy - d / 2, d, d)
        _alpha_fill(shp, col, 0.85 - 0.12 * i)
    _callouts(slide, t, items, x + w * 0.5, y, w * 0.5, h, cc)


def iceberg(slide, t, items, x, y, w, h):
    cc = cycle(t)
    P = _lazy()
    cx = x + h / 2 + 0.1
    water = y + h * 0.34
    P.rect(slide, x, water, w, y + h - water, fill=_mix(t.palette.secondary, t.palette.bg, 0.78))
    tip = h * 0.36
    _auto(slide, MSO_SHAPE.ISOSCELES_TRIANGLE, cx - tip * 0.8, y, tip * 1.6, water - y,
          fill=t.palette.primary)
    _auto(slide, MSO_SHAPE.ISOSCELES_TRIANGLE, cx - tip * 1.15, water, tip * 2.3, (y + h) - water,
          fill=_mix(t.palette.primary, t.palette.bg, 0.55), rotation=180)
    if items:
        _label(slide, t, cx, (y + water) / 2 + 0.1, tip * 1.4, 0.5,
               items[0].get("label", "Visible"), size=12, color=_on(t.palette.primary))
    _callouts(slide, t, items[1:], x + w * 0.5, water, w * 0.5, (y + h) - water, cc, start=1)


def orbit(slide, t, items, x, y, w, h):
    n = max(len(items) - 1, 1)
    sats = items[1:] if len(items) > 1 else items
    cc = cycle(t)
    cx, cy = x + w / 2, y + h / 2
    rx, ry = w * 0.34, h * 0.36
    # orbit ring
    ring = _auto(slide, MSO_SHAPE.OVAL, cx - rx, cy - ry, rx * 2, ry * 2,
                 line=_mix(t.palette.muted, t.palette.bg, 0.3), line_w=1.25)
    hub = items[0] if items else {"label": ""}
    r0 = 1.3
    shp = _auto(slide, MSO_SHAPE.OVAL, cx - r0 / 2, cy - r0 / 2, r0, r0, line=t.palette.primary, line_w=2)
    _alpha_fill(shp, t.palette.primary, 0.16)
    _label(slide, t, cx, cy, r0 * 0.92, r0 * 0.7, hub.get("label", ""), size=12.5, color=t.palette.text)
    for i in range(n):
        a = math.radians(-90 + i * 360 / n)
        px, py = cx + rx * math.cos(a), cy + ry * math.sin(a)
        col = cc[(i + 1) % len(cc)]
        r = 0.85
        s = _auto(slide, MSO_SHAPE.OVAL, px - r / 2, py - r / 2, r, r, line=col, line_w=2)
        _alpha_fill(s, col, 0.16)
        _label(slide, t, px, py, r * 0.95, r * 0.7, sats[i].get("label", ""), size=10.5, color=t.palette.text)


def gears(slide, t, items, x, y, w, h):
    n = len(items) or 1
    cc = cycle(t)
    xs = _seq_positions(n, x, w)
    gsize = min(1.7, (xs[1] - xs[0]) * 1.1 if n > 1 else 1.7)
    for i, cx in enumerate(xs):
        col = cc[i % len(cc)]
        cy = y + h / 2 - 0.4 + (0.25 if i % 2 else -0.25)
        shp = _auto(slide, MSO_SHAPE.GEAR_6, cx - gsize / 2, cy - gsize / 2, gsize, gsize, line=col, line_w=2)
        _alpha_fill(shp, col, 0.18)
        _label(slide, t, cx, y + h - 0.4, 1.9, 0.6, items[i].get("label", ""), size=12, color=t.palette.text)


def infinity_loop(slide, t, items, x, y, w, h):
    cc = cycle(t)
    cy = y + h / 2
    rx = min(2.2, w * 0.3)
    left = x + w / 2 - rx * 0.7
    right = x + w / 2 + rx * 0.7
    for i, c in enumerate((left, right)):
        col = cc[i % len(cc)]
        _auto(slide, MSO_SHAPE.OVAL, c - rx / 2, cy - rx / 2, rx, rx, line=col, line_w=4)
        if i < len(items):
            _label(slide, t, c, cy, rx * 0.8, 0.7, items[i].get("label", ""), size=12.5, color=col)


def hub(slide, t, items, x, y, w, h):
    n = len(items) or 1
    cc = cycle(t)
    cx, cy = x + w / 2, y + h / 2
    rx, ry = w * 0.34, h * 0.37
    P = _lazy()
    pos = [(cx + rx * math.cos(math.radians(-90 + i * 360 / n)),
            cy + ry * math.sin(math.radians(-90 + i * 360 / n))) for i in range(n)]
    R = 0.65                          # centre circle radius (in)
    bw, bh = 1.9, 0.62                # satellite box size (in)
    gap = 0.06
    # connectors from the circle EDGE to the box EDGE (not centre-to-centre) so the
    # lines never cross the hub text or the satellite labels.
    for (px, py) in pos:
        dx, dy = px - cx, py - cy
        dist = math.hypot(dx, dy) or 1.0
        ux, uy = dx / dist, dy / dist
        sx, sy = cx + ux * (R + gap), cy + uy * (R + gap)
        ax, ay = abs(ux) or 1e-6, abs(uy) or 1e-6
        tb = min((bw / 2) / ax, (bh / 2) / ay)
        ex, ey = px - ux * (tb + gap), py - uy * (tb + gap)
        _connector(slide, t, sx, sy, ex, ey)
    s = _auto(slide, MSO_SHAPE.OVAL, cx - R, cy - R, R * 2, R * 2, line=t.palette.primary, line_w=2)
    _alpha_fill(s, t.palette.primary, 0.16)
    _label(slide, t, cx, cy, 1.2, 0.9, "Core", size=12.5, color=t.palette.text)
    for i, (px, py) in enumerate(pos):
        col = cc[i % len(cc)]
        shp = _auto(slide, MSO_SHAPE.ROUNDED_RECTANGLE, px - bw / 2, py - bh / 2, bw, bh, line=col, line_w=1.5, adj=0.3)
        _alpha_fill(shp, col, 0.14)
        _label(slide, t, px, py, bw - 0.2, bh - 0.1, items[i].get("label", ""), size=11, color=t.palette.text)


def content_center(items):
    return "Core"


def venn(slide, t, items, x, y, w, h):
    n = min(len(items), 3) or 1
    cc = cycle(t)
    cy = y + h / 2
    d = min(h * 0.92, w * 0.46)
    if n <= 2:
        centres = [(x + w / 2 - d * 0.28, cy), (x + w / 2 + d * 0.28, cy)][:n]
    else:
        centres = [(x + w / 2 - d * 0.3, cy - d * 0.18), (x + w / 2 + d * 0.3, cy - d * 0.18),
                   (x + w / 2, cy + d * 0.3)]
    for i, (px, py) in enumerate(centres):
        col = cc[i % len(cc)]
        shp = _auto(slide, MSO_SHAPE.OVAL, px - d / 2, py - d / 2, d, d, line=col, line_w=2)
        _alpha_fill(shp, col, 0.4)
    for i, (px, py) in enumerate(centres):
        col = cc[i % len(cc)]
        ox = -d * 0.32 if i == 0 else (d * 0.32 if i == 1 else 0)
        _label(slide, t, px + ox, py, 1.7, 0.8, items[i].get("label", ""), size=12, color=t.palette.text)


def versus(slide, t, items, x, y, w, h):
    cc = cycle(t)
    while len(items) < 2:
        items.append({"label": ""})
    pw = (w - 0.9) / 2
    for i in range(2):
        bx = x if i == 0 else x + pw + 0.9
        col = cc[i % len(cc)]
        shp = _auto(slide, MSO_SHAPE.ROUNDED_RECTANGLE, bx, y, pw, h, line=col, line_w=2, adj=0.06)
        _alpha_fill(shp, col, 0.14)
        _label(slide, t, bx + pw / 2, y + 0.7, pw - 0.4, 0.9,
               items[i].get("label", ""), size=18, color=col)
        body = items[i].get("body")
        if body:
            _label(slide, t, bx + pw / 2, y + h / 2 + 0.4, pw - 0.5, h * 0.5,
                   body, size=12.5, color=t.palette.text, bold=False, anchor=MSO_ANCHOR.TOP)
    badge = 0.9
    s = _auto(slide, MSO_SHAPE.OVAL, x + w / 2 - badge / 2, y + h / 2 - badge / 2, badge, badge, fill=t.palette.primary)
    _label(slide, t, x + w / 2, y + h / 2, badge, badge, "VS", size=20, color=_on(t.palette.primary))


def quadrant(slide, t, items, x, y, w, h):
    cc = cycle(t)
    P = _lazy()
    mx, my = x + w / 2, y + h / 2
    quads = [(x, y), (mx, y), (mx, my), (x, my)]
    for i, (qx, qy) in enumerate(quads):
        col = cc[i % len(cc)]
        shp = _auto(slide, MSO_SHAPE.ROUNDED_RECTANGLE, qx + 0.04, qy + 0.04, w / 2 - 0.08, h / 2 - 0.08, adj=0.04)
        _alpha_fill(shp, col, 0.1)
    P.rect(slide, mx - 0.012, y, 0.024, h, fill=_mix(t.palette.text, t.palette.bg, 0.6))
    P.rect(slide, x, my - 0.012, w, 0.024, fill=_mix(t.palette.text, t.palette.bg, 0.6))
    for i, it in enumerate(items[:4]):
        q = it.get("q", i) % 4
        qx, qy = quads[q]
        _label(slide, t, qx + w / 4, qy + h / 4, w / 2 - 0.3, h / 2 - 0.3,
               it.get("label", ""), size=13, color=t.palette.text)


def layers(slide, t, items, x, y, w, h):
    n = len(items) or 1
    cc = cycle(t)
    cx = x + w * 0.32
    bw = min(3.4, w * 0.5)
    gap = 0.12
    sh = min(0.8, (h - gap * (n - 1)) / n)
    P = _lazy()
    for i in range(n):
        col = cc[i % len(cc)]
        by = y + h - (i + 1) * (sh + gap) + gap
        # parallelogram slab for an isometric feel
        _auto(slide, MSO_SHAPE.PARALLELOGRAM, cx - bw / 2, by, bw, sh, fill=col, adj=0.25)
        ly = by + sh / 2
        _connector(slide, t, cx + bw / 2, ly, x + w * 0.66, ly, dashed=True)
        P.text(slide, x + w * 0.68, ly - 0.22, w * 0.32, 0.44, items[i].get("label", ""),
               size=13, color=t.palette.text, bold=True, anchor=MSO_ANCHOR.MIDDLE, font=t.fonts.heading_pptx)


def funnel3d(slide, t, items, x, y, w, h):
    n = len(items) or 1
    cc = cycle(t)
    gap = 0.1
    bh = min(1.0, (h - gap * (n - 1)) / n)
    cx = x + w / 2
    wtop, wbot = w * 0.62, w * 0.22
    for i in range(n):
        by = y + i * (bh + gap)
        bwid = wtop - (wtop - wbot) * (i / max(n - 1, 1))
        col = cc[i % len(cc)]
        # inverted trapezoid (wide at top): TRAPEZOID rotated 180
        _auto(slide, MSO_SHAPE.TRAPEZOID, cx - bwid / 2, by, bwid, bh, fill=col, rotation=180, adj=0.2)
        _label(slide, t, cx, by + bh / 2, bwid * 0.7, bh * 0.8, items[i].get("label", ""),
               size=13, color=_on(col))
        val = items[i].get("value", "")
        if val not in (None, ""):
            _lazy().text(slide, cx + bwid / 2 + 0.1, by, 1.2, bh, str(val), size=13, color=col,
                         bold=True, anchor=MSO_ANCHOR.MIDDLE, font=t.fonts.heading_pptx)


def pyramid3d(slide, t, items, x, y, w, h):
    n = len(items) or 1
    cc = cycle(t)
    cx = x + w * 0.32
    gap = 0.06
    sh = (h - gap * (n - 1)) / n
    base = min(3.2, w * 0.5)
    P = _lazy()
    for i in range(n):
        col = cc[i % len(cc)]
        by = y + i * (sh + gap)
        if i == 0:
            _auto(slide, MSO_SHAPE.ISOSCELES_TRIANGLE, cx - base * 0.5 / n, by, base / n, sh, fill=col)
        else:
            wid = base * (i + 1) / n
            _auto(slide, MSO_SHAPE.TRAPEZOID, cx - wid / 2, by, wid, sh, fill=col, rotation=180, adj=0.18)
        ly = by + sh / 2
        _connector(slide, t, cx + base * (i + 1) / (2 * n), ly, x + w * 0.66, ly, dashed=True)
        P.text(slide, x + w * 0.68, ly - 0.2, w * 0.32, 0.4, items[i].get("label", ""),
               size=12.5, color=t.palette.text, bold=True, anchor=MSO_ANCHOR.MIDDLE, font=t.fonts.heading_pptx)


def puzzle(slide, t, items, x, y, w, h):
    n = len(items) or 1
    cc = cycle(t)
    gap = 0.06
    pw = (w - gap * (n - 1)) / n
    ph = min(2.4, h * 0.8)
    py = y + (h - ph) / 2
    for i in range(n):
        px = x + i * (pw + gap)
        col = cc[i % len(cc)]
        _auto(slide, MSO_SHAPE.ROUNDED_RECTANGLE, px, py, pw, ph, fill=col, adj=0.05)
        if i < n - 1:                       # knob bridging to the next piece
            k = 0.34
            s = _auto(slide, MSO_SHAPE.OVAL, px + pw - k / 2, py + ph / 2 - k / 2, k, k, fill=col)
        _label(slide, t, px + pw / 2, py + ph / 2, pw - 0.2, ph - 0.2,
               items[i].get("label", ""), size=13, color=_on(col))


def swoosh(slide, t, items, x, y, w, h):
    n = len(items) or 1
    cc = cycle(t)
    _auto(slide, MSO_SHAPE.CURVED_UP_ARROW, x, y, w, h, fill=_mix(t.palette.primary, t.palette.bg, 0.1))
    # milestones along an implied diagonal
    for i in range(n):
        frac = (i + 0.5) / n
        px = x + w * frac
        py = y + h - h * frac
        col = cc[i % len(cc)]
        d = 0.34
        _auto(slide, MSO_SHAPE.OVAL, px - d / 2, py - d / 2, d, d, fill=col)
        _label(slide, t, px, py - 0.55, 1.8, 0.5, items[i].get("label", ""), size=11.5, color=t.palette.text)


def diamonds(slide, t, items, x, y, w, h):
    n = len(items) or 1
    cc = cycle(t)
    xs = _seq_positions(n, x, w)
    P = _lazy()
    for i, cx in enumerate(xs):
        cy = y + 0.6 + (h - 1.4) * (i / (n - 1) if n > 1 else 0)
        col = cc[i % len(cc)]
        d = 0.95
        _auto(slide, MSO_SHAPE.DIAMOND, cx - d / 2, cy - d / 2, d, d, fill=col)
        _label(slide, t, cx, cy, d * 0.8, d * 0.7, str(i + 1), size=15, color=_on(col))
        from pptx.enum.text import PP_ALIGN
        side_left = (i % 2 == 0)
        lx = cx + (0.6 if side_left else -2.4)
        P.text(slide, lx, cy - 0.25, 1.9, 0.5, items[i].get("label", ""), size=12.5,
               color=t.palette.text, bold=True,
               align=PP_ALIGN.LEFT if side_left else PP_ALIGN.RIGHT,
               anchor=MSO_ANCHOR.MIDDLE, font=t.fonts.heading_pptx)


# ----------------------------------------------------------------- shared bits
def _connector(slide, t, x0, y0, x1, y1, *, dashed=False):
    """A thin straight connector line between two points (inches)."""
    from pptx.enum.shapes import MSO_CONNECTOR
    P = _lazy()
    cn = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x0), Inches(y0),
                                    Inches(x1), Inches(y1))
    cn.shadow.inherit = False
    cn.line.color.rgb = P._rgb(_mix(t.palette.muted, t.palette.bg, 0.25))
    cn.line.width = Pt(1.5)
    if dashed:
        try:
            from pptx.oxml.ns import qn
            ln = cn.line._get_or_add_ln()
            d = ln.makeelement(qn('a:prstDash'), {'val': 'dash'})
            ln.append(d)
        except Exception:
            pass


def _callouts(slide, t, items, x, y, w, h, cc, *, start=0):
    """A vertical stack of bullet + label (+ body) callouts on the right side."""
    P = _lazy()
    n = len(items) or 1
    step = h / n
    for i, it in enumerate(items):
        cy = y + step * i + step / 2
        col = cc[(i + start) % len(cc)]
        _auto(slide, MSO_SHAPE.OVAL, x, cy - 0.07, 0.14, 0.14, fill=col)
        P.text(slide, x + 0.28, cy - 0.34, w - 0.3, 0.34, it.get("label", ""), size=13.5,
               color=t.palette.text, bold=True, anchor=MSO_ANCHOR.MIDDLE, font=t.fonts.heading_pptx)
        if it.get("body"):
            P.text(slide, x + 0.28, cy + 0.02, w - 0.3, 0.5, it.get("body"), size=11,
                   color=t.palette.muted, font=t.fonts.body_pptx, line_spacing=1.2)


# ====================================================================== frameworks
def bullet(slide, t, items, x, y, w, h):
    p = t.palette
    n = len(items) or 1
    cc = cycle(t)
    P = _lazy()
    gmax = max([it.get("max") or 0 for it in items] + [it.get("value", 0) or 0 for it in items]
               + [it.get("target", 0) or 0 for it in items] + [1])
    top = y + 0.12
    rh = min(0.95, (h - 0.2) / n)
    tx0 = x + 2.1; full = w - 3.4
    for i, it in enumerate(items):
        by = top + i * rh
        m = it.get("max") or gmax or 1
        P.text(slide, x, by, 2.0, rh, str(it.get("label", "")), size=12.5, color=p.text, bold=True,
               anchor=MSO_ANCHOR.MIDDLE, font=t.fonts.heading_pptx)
        bands = it.get("bands")
        if isinstance(bands, list) and bands:
            for j, b in enumerate(sorted([float(v) for v in bands], reverse=True)):
                shp = _auto(slide, MSO_SHAPE.ROUNDED_RECTANGLE, tx0, by + rh * 0.18,
                            full * min(1, b / m), rh * 0.4, adj=0.5)
                _alpha_fill(shp, _mix(p.muted, p.text, j * 0.14), 0.10 + 0.05 * j)
        else:
            tr = _auto(slide, MSO_SHAPE.ROUNDED_RECTANGLE, tx0, by + rh * 0.18, full, rh * 0.4, adj=0.5)
            _alpha_fill(tr, p.muted, 0.14)
        frac = max(0, min(1, (it.get("value", 0) or 0) / m))
        _auto(slide, MSO_SHAPE.ROUNDED_RECTANGLE, tx0, by + rh * 0.29, max(full * frac, 0.04),
              rh * 0.2, fill=cc[i % len(cc)], adj=0.5)
        tgt = it.get("target")
        if tgt is not None:
            tfrac = max(0, min(1, tgt / m))
            P.rect(slide, tx0 + full * tfrac - 0.015, by + rh * 0.12, 0.03, rh * 0.52, fill=p.text)
        P.text(slide, tx0 + full + 0.12, by, 1.0, rh, str(it.get("value", "")), size=13,
               color=cc[i % len(cc)], bold=True, anchor=MSO_ANCHOR.MIDDLE, font=t.fonts.heading_pptx)


_SWOT_COLORS = ["#16C784", "#F5A524", "#3B82F6", "#FF6B6B"]


def swot(slide, t, items, x, y, w, h):
    p = t.palette
    P = _lazy()
    items = list(items)
    while len(items) < 4:
        items.append({"label": "", "points": []})
    gap = 0.18
    pw = (w - gap) / 2; ph = (h - gap) / 2
    order = [(0, 0), (1, 0), (0, 1), (1, 1)]
    for i in range(4):
        it = items[i]; col = _SWOT_COLORS[i]
        cc, rr = order[it.get("q", i) % 4] if isinstance(it.get("q"), int) else order[i]
        px = x + cc * (pw + gap); py = y + rr * (ph + gap)
        shp = _auto(slide, MSO_SHAPE.ROUNDED_RECTANGLE, px, py, pw, ph, line=col, line_w=2, adj=0.05)
        _alpha_fill(shp, col, 0.12)
        _auto(slide, MSO_SHAPE.ROUNDED_RECTANGLE, px, py, pw, 0.4, fill=col, adj=0.12)
        _label(slide, t, px + pw / 2, py + 0.2, pw - 0.3, 0.36, str(it.get("label", "")),
               size=14, color=_on(col))
        pts = it.get("points")
        if isinstance(pts, list) and pts:
            runs = [("• " + str(pp), {"size": 11, "bold": False, "color": p.text,
                                       "space_after": 4, "line_spacing": 1.2}) for pp in pts[:4]]
            P.text(slide, px + 0.22, py + 0.55, pw - 0.44, ph - 0.7, runs, anchor=MSO_ANCHOR.TOP,
                   font=t.fonts.body_pptx)
        elif it.get("body"):
            P.text(slide, px + 0.22, py + 0.55, pw - 0.44, ph - 0.7, str(it["body"]), size=12.5,
                   color=p.text, anchor=MSO_ANCHOR.TOP, font=t.fonts.body_pptx, line_spacing=1.3)


def gauge(slide, t, items, x, y, w, h):
    p = t.palette
    P = _lazy()
    first = items[0] if items else {}
    val = first.get("value", 0)
    vmin = first.get("min", 0)
    vmax = first.get("max") or 100
    target = first.get("target")
    label = first.get("label", "")
    # the BLOCK_ARC bbox is a full square but only its top half draws, so anchor
    # the box bottom to the content area (else the empty lower half spills off-slide)
    gr = min(w * 0.32, h * 0.46)
    cx = x + w / 2; cy = y + h - gr - 0.05
    box = (cx - gr, cy - gr, 2 * gr, 2 * gr)
    track = _auto(slide, MSO_SHAPE.BLOCK_ARC, *box)
    _alpha_fill(track, _mix(p.surface, p.text, 0.12), 1.0)
    try:
        track.adjustments[0] = 180.0; track.adjustments[1] = 0.0; track.adjustments[2] = 0.5
    except Exception:
        pass
    rng = (vmax - vmin) or 1
    vf = max(0.0, min(1.0, (val - vmin) / rng))
    if vf > 0.01:
        from .assets import heat_ramp
        arc = _auto(slide, MSO_SHAPE.BLOCK_ARC, *box, fill=heat_ramp(vf, p.dark))
        try:
            arc.adjustments[0] = 180.0; arc.adjustments[1] = (180.0 + 180.0 * vf) % 360.0
            arc.adjustments[2] = 0.5
        except Exception:
            pass
    if target is not None:
        tf = max(0.0, min(1.0, (target - vmin) / rng))
        ang = math.radians(180 + 180 * tf)
        tick = P.rect(slide, cx - 0.02, cy - gr, 0.04, gr * 0.5, fill=p.text)
        try:
            tick.rotation = (180 + 180 * tf) % 360
        except Exception:
            pass
    P.text(slide, cx - 1.4, cy - gr * 0.62, 2.8, 0.8, str(val), size=40, color=p.text, bold=True,
           align=PP_ALIGN_CENTER(), anchor=MSO_ANCHOR.MIDDLE, font=t.fonts.heading_pptx)
    if label:
        P.text(slide, cx - 2.0, cy + 0.04, 4.0, 0.34, str(label), size=12.5, color=p.muted,
               align=PP_ALIGN_CENTER(), font=t.fonts.body_pptx)


def org(slide, t, items, x, y, w, h):
    from .diagram_kit import tree_layout
    p = t.palette
    cc = cycle(t)
    P = _lazy()
    nodes, maxd, children = tree_layout(items)
    pad = 0.2; usable = w - 2 * pad
    rowh = min(1.4, (h - 0.2) / (maxd + 1))
    leaves = sum(1 for i in range(len(items)) if not children[i]) or 1
    bw = min(usable / leaves * 0.9, 2.1); bh = 0.62

    def CX(i): return x + pad + nodes[i]["x"] * usable

    def CY(i): return y + 0.1 + nodes[i]["depth"] * rowh + rowh / 2
    for i, it in enumerate(items):                       # connectors first
        par = it.get("parent", -1)
        if isinstance(par, int) and 0 <= par < len(items) and par != i:
            try:
                from pptx.enum.shapes import MSO_CONNECTOR
                cn = slide.shapes.add_connector(MSO_CONNECTOR.ELBOW, Inches(CX(par)),
                                                Inches(CY(par) + bh / 2), Inches(CX(i)),
                                                Inches(CY(i) - bh / 2))
                cn.shadow.inherit = False
                cn.line.color.rgb = P._rgb(_mix(p.muted, p.bg, 0.25))
                cn.line.width = Pt(1.5)
            except Exception:
                _connector(slide, t, CX(par), CY(par) + bh / 2, CX(i), CY(i) - bh / 2)
    for i, it in enumerate(items):
        col = cc[nodes[i]["depth"] % len(cc)]; cx, cy = CX(i), CY(i)
        shp = _auto(slide, MSO_SHAPE.ROUNDED_RECTANGLE, cx - bw / 2, cy - bh / 2, bw, bh,
                    line=col, line_w=1.8, adj=0.12)
        _alpha_fill(shp, col, 0.14)
        role = it.get("body") or it.get("role")
        runs = ([(str(it.get("label", "")), {"size": 12.5, "bold": True, "color": p.text}),
                 (str(role), {"size": 10, "bold": False, "color": p.muted})] if role
                else str(it.get("label", "")))
        _label(slide, t, cx, cy, bw - 0.15, bh - 0.08, runs, size=12.5, color=p.text)


def PP_ALIGN_CENTER():
    from pptx.enum.text import PP_ALIGN
    return PP_ALIGN.CENTER


# ===================================================================== registry
KINDS = {
    "road": road, "chain": chain, "arrows": arrows, "arrow_bars": arrow_bars,
    "steps": steps, "bubbles": bubbles, "cluster": cluster, "pillars": pillars,
    "concentric": concentric, "bullseye": bullseye, "iceberg": iceberg,
    "orbit": orbit, "gears": gears, "infinity": infinity_loop, "hub": hub,
    "venn": venn, "versus": versus, "quadrant": quadrant, "layers": layers,
    "funnel3d": funnel3d, "pyramid3d": pyramid3d, "puzzle": puzzle,
    "swoosh": swoosh, "diamonds": diamonds,
    "bullet": bullet, "swot": swot, "gauge": gauge, "org": org,
}


def render(kind: str, slide, t: Theme, content: dict, x, y, w, h) -> None:
    canonical = resolve(kind)
    fn = KINDS.get(canonical)
    items = items_of(content)[:6]
    if not fn or not items:
        P = _lazy()
        from pptx.enum.text import PP_ALIGN
        P.text(slide, x, y + h / 2 - 0.3, w, 0.6,
               "diagram unavailable" if not fn else "no diagram items",
               size=14, color=t.palette.muted, align=PP_ALIGN.CENTER, font=t.fonts.body_pptx)
        return
    try:
        fn(slide, t, items, x, y, w, h)
    except Exception:  # noqa: BLE001 — one bad diagram must never sink the deck
        P = _lazy()
        from pptx.enum.text import PP_ALIGN
        P.text(slide, x, y + h / 2 - 0.3, w, 0.6, "diagram data unavailable",
               size=14, color=t.palette.muted, align=PP_ALIGN.CENTER, font=t.fonts.body_pptx)
