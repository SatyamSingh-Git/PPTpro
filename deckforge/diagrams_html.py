"""
HTML/SVG renderers for the `diagram` archetype.

Each function takes the slide `content` dict + the `Theme` and returns an inline
SVG string (so it scales and prints to PDF identically). They all draw on the
shared `Canvas` from `diagram_kit`, which keeps colour, type and geometry
consistent across the whole family.

`render(kind, content, theme)` dispatches by kind; `KINDS` lists the canonical
kinds and `ALIASES` maps Gamma's many names onto them. Adding a kind = one
function + one registry line.
"""
from __future__ import annotations

import math

from .diagram_kit import Canvas, VBW, VBH, clip, wrap_words, ring_positions, \
    row_positions, items_of, tree_layout
from .theme import Theme

MID = VBH / 2


# ----------------------------------------------------------- shared label bits
def _node_label(c: Canvas, x, y, it, *, below=True, gap=18, w=150, color=None):
    """Title (+ optional body) stacked above/below a node centred at x,y."""
    color = color or c.p.text
    title = clip(it.get("label", ""), 26)
    body = it.get("body", "")
    per = max(10, int(w / 7.2))
    sign = 1 if below else -1
    ty = y + sign * gap
    if not below:
        # place title then body going UP → title is highest
        blines = wrap_words(body, per, 2) if body else []
        base = ty - (len(blines)) * 15
        c.text(x, base, title, size=15.5, weight=700, fill=color, family=c.famh)
        for j, ln in enumerate(blines):
            c.text(x, base + 18 + j * 15, ln, size=12, weight=500, fill=c.p.muted)
    else:
        c.text(x, ty, title, size=15.5, weight=700, fill=color, family=c.famh)
        if body:
            blines = wrap_words(body, per, 2)
            for j, ln in enumerate(blines):
                c.text(x, ty + 19 + j * 15, ln, size=12, weight=500, fill=c.p.muted)


# ===================================================================== SEQUENCE
def road(content: dict, t: Theme) -> str:
    items = items_of(content)[:6]
    n = len(items) or 1
    c = Canvas(t)
    xs = [x for x, _ in row_positions(n, 130, VBW - 130, MID)]
    ys = [MID - 64 if i % 2 == 0 else MID + 64 for i in range(n)]
    pts = list(zip(xs, ys))
    # the road: a thick soft band with a dashed centre line
    d = f"M70,{MID:.0f}"
    prev = (70, MID)
    for (x, y) in pts + [(VBW - 70, MID)]:
        mx = (prev[0] + x) / 2
        d += f" C{mx:.1f},{prev[1]:.1f} {mx:.1f},{y:.1f} {x:.1f},{y:.1f}"
        prev = (x, y)
    c.path(d, stroke=c.alpha(c.p.primary, 0.16), sw=34)
    c.path(d, stroke=c.alpha(c.p.text, 0.45), sw=2, dash="2 14")
    for i, (x, y) in enumerate(pts):
        col = c.color(i)
        c.circle(x, y, 26, fill=col, stroke=t.palette.bg, sw=4)
        c.text(x, y + 6, str(i + 1), size=19, weight=800, fill=c.on(col), family=c.famh)
        _node_label(c, x, y, items[i], below=(i % 2 == 1), gap=46, w=170)
    return c.svg()


def chain(content: dict, t: Theme) -> str:
    items = items_of(content)[:6]
    n = len(items) or 1
    c = Canvas(t)
    xs = [x for x, _ in row_positions(n, 110, VBW - 110, MID)]
    r = min(52, (xs[1] - xs[0]) * 0.62) if n > 1 else 52
    for i, x in enumerate(xs):
        col = c.color(i)
        c.circle(x, MID, r, stroke=col, sw=9, fill=c.alpha(col, 0.06))
        c.circle(x, MID, r - 11, stroke=c.alpha(col, 0.35), sw=2.5)
        c.text(x, MID + 7, str(i + 1), size=22, weight=800, fill=col, family=c.famh)
        _node_label(c, x, MID, items[i], below=(i % 2 == 1), gap=r + 22, w=150)
    return c.svg()


def arrows(content: dict, t: Theme) -> str:
    items = items_of(content)[:6]
    n = len(items) or 1
    c = Canvas(t)
    pad, gap = 70, 14
    notch = 28
    total = VBW - 2 * pad
    bw = (total - gap * (n - 1)) / n
    h, y = 150, MID - 75
    for i in range(n):
        x = pad + i * (bw + gap)
        col = c.color(i)
        c.chevron(x, y, bw, h, notch, fill=c.alpha(col, 0.92) if i == 0 else c.mix(col, t.palette.bg, 0.0))
        c.chevron(x, y, bw, h, notch, fill=col, opacity=0.9)
        cx = x + bw / 2 + notch / 2
        c.text(cx, y - 16, f"{i + 1:02d}", size=14, weight=800, fill=col, family=c.famh)
        lines = wrap_words(items[i].get("label", ""), max(8, int(bw / 8)), 2)
        c.textlines(cx, y + h / 2 - (len(lines) - 1) * 9 + 4, lines, size=15, lh=18,
                    weight=700, fill=c.on(col), family=c.famh)
        body = items[i].get("body")
        if body:
            bl = wrap_words(body, max(10, int(bw / 6.4)), 2)
            c.textlines(cx, y + h + 26, bl, size=11.5, lh=14, weight=500, fill=c.p.muted)
    return c.svg()


def arrow_bars(content: dict, t: Theme) -> str:
    items = items_of(content)[:6]
    n = len(items) or 1
    c = Canvas(t)
    top, gap = 60, 16
    bh = min(58, (VBH - 2 * top - gap * (n - 1)) / n)
    x0, full = 120, VBW - 260
    for i in range(n):
        y = top + i * (bh + gap)
        frac = 0.42 + 0.58 * (i / (n - 1) if n > 1 else 1)   # growth/ranking
        bw = full * frac
        col = c.color(i)
        c.chevron(x0, y, bw, bh, 22, fill=col, opacity=0.92)
        c.text(x0 + 24, y + bh / 2 + 6, clip(items[i].get("label", ""), int(bw / 9)),
               size=15.5, weight=700, fill=c.on(col), anchor="start", family=c.famh)
        val = items[i].get("value", "")
        if val not in (None, ""):
            c.text(x0 + bw + 30, y + bh / 2 + 6, str(val), size=18, weight=800,
                   fill=col, anchor="start", family=c.famh)
    return c.svg()


def steps(content: dict, t: Theme) -> str:
    """Ascending staircase blocks (progress / slope)."""
    items = items_of(content)[:6]
    n = len(items) or 1
    c = Canvas(t)
    pad = 90
    bw = (VBW - 2 * pad) / n * 0.84
    gap = (VBW - 2 * pad) / n
    base = VBH - 70
    for i in range(n):
        x = pad + i * gap
        h = 90 + (VBH - 190) * (i / (n - 1) if n > 1 else 1)
        col = c.color(i)
        c.rrect(x, base - h, bw, h, 10, fill=c.alpha(col, 0.9))
        c.rrect(x, base - h, bw, 8, 4, fill=col)
        c.text(x + bw / 2, base - h - 14, clip(items[i].get("label", ""), int(bw / 7)),
               size=14, weight=700, fill=c.p.text, family=c.famh)
        val = items[i].get("value", "")
        if val not in (None, ""):
            c.text(x + bw / 2, base - h + 34, str(val), size=20, weight=800, fill=c.on(col), family=c.famh)
    c.line(pad - 14, base, VBW - pad + bw + 14, base, stroke=c.alpha(c.p.text, 0.25), sw=2)
    return c.svg()


def bubbles(content: dict, t: Theme) -> str:
    items = items_of(content)[:6]
    n = len(items) or 1
    c = Canvas(t)
    xs = [x for x, _ in row_positions(n, 130, VBW - 130, MID)]
    rmax, rmin = 78, 40
    for i, x in enumerate(xs):
        r = rmax - (rmax - rmin) * (i / (n - 1) if n > 1 else 0)
        col = c.color(i)
        c.circle(x, MID - 10, r, fill=c.alpha(col, 0.18), stroke=col, sw=2.5)
        lab = clip(items[i].get("label", ""), int(r / 4.4))
        c.text(x, MID - 4, lab, size=14, weight=700, fill=c.p.text, family=c.famh)
        val = items[i].get("value", "")
        if val not in (None, ""):
            c.text(x, MID - 10 - r - 12, str(val), size=16, weight=800, fill=col, family=c.famh)
        body = items[i].get("body")
        if body:
            c.textlines(x, MID + r + 18, wrap_words(body, 22, 2), size=12, lh=14,
                        weight=500, fill=c.p.muted)
    return c.svg()


def cluster(content: dict, t: Theme) -> str:
    """Connected / packed circles: a centre node ringed by satellites, all linked."""
    items = items_of(content)[:6]
    n = len(items) or 1
    c = Canvas(t)
    cx, cy = VBW / 2, MID
    pos = ring_positions(n, cx, cy, 300, 165)
    rsat = 56
    for (x, y) in pos:                                   # links stop at the circle edge
        dx, dy = x - cx, y - cy
        dist = math.hypot(dx, dy) or 1.0
        ex, ey = x - dx / dist * (rsat + 2), y - dy / dist * (rsat + 2)
        c.line(cx, cy, ex, ey, stroke=c.alpha(c.p.muted, 0.5), sw=2)
    for i, (x, y) in enumerate(pos):
        col = c.color(i)
        c.circle(x, y, rsat, fill=c.alpha(col, 0.16), stroke=col, sw=2.5)
        c.textlines(x, y + 2, wrap_words(items[i].get("label", ""), 13, 2), size=13.5,
                    lh=16, weight=700, fill=c.p.text, family=c.famh)
    return c.svg()


def pillars(content: dict, t: Theme) -> str:
    """Columns standing on a base — pillars/foundations of a strategy."""
    items = items_of(content)[:6]
    n = len(items) or 1
    c = Canvas(t)
    pad = 90
    gap = 26
    cw = (VBW - 2 * pad - gap * (n - 1)) / n
    base = VBH - 96
    top = 96
    h = base - top
    c.rrect(pad - 26, top - 22, VBW - 2 * (pad - 26), 16, 6, fill=c.alpha(c.p.primary, 0.85))  # pediment
    for i in range(n):
        x = pad + i * (cw + gap)
        col = c.color(i)
        c.rrect(x, top, cw, h, 6, fill=c.alpha(col, 0.16), stroke=col, sw=2)
        c.rrect(x - 6, top - 4, cw + 12, 12, 3, fill=col)        # capital
        c.text(x + cw / 2, top + 36, str(i + 1), size=20, weight=800, fill=col, family=c.famh)
        c.textlines(x + cw / 2, top + h / 2, wrap_words(items[i].get("label", ""),
                    max(8, int(cw / 8)), 3), size=13.5, lh=17, weight=700, fill=c.p.text, family=c.famh)
    c.rrect(pad - 34, base, VBW - 2 * (pad - 34), 16, 6, fill=c.alpha(c.p.primary, 0.85))      # base
    return c.svg()


# =================================================================== CONCENTRIC
def concentric(content: dict, t: Theme) -> str:
    """Nested rings/diamonds from a broad outer layer to a core, labels to the right."""
    items = items_of(content)[:5]
    n = len(items) or 1
    c = Canvas(t)
    shape = (content.get("shape") or "circle").lower()
    cx, cy = 330, MID
    rmax = 188
    for i in range(n):
        r = rmax * (1 - i / n)
        col = c.color(i)
        if shape == "diamond":
            c.diamond(cx, cy, r, r * 0.86, fill=c.alpha(col, 0.18 + 0.08 * i), stroke=col, sw=2)
        else:
            c.circle(cx, cy, r, fill=c.alpha(col, 0.16 + 0.08 * i), stroke=col, sw=2)
    # callout labels on the right, top→in
    lx = 600
    ystep = (VBH - 120) / max(n, 1)
    for i in range(n):
        y = 80 + i * ystep
        col = c.color(i)
        c.circle(lx - 26, y - 5, 7, fill=col)
        c.text(lx, y, clip(items[i].get("label", ""), 30), size=16, weight=700,
               fill=c.p.text, anchor="start", family=c.famh)
        body = items[i].get("body")
        if body:
            c.textlines(lx, y + 20, wrap_words(body, 42, 2), size=12.5, lh=15,
                        weight=500, fill=c.p.muted, anchor="start")
    return c.svg()


def bullseye(content: dict, t: Theme) -> str:
    """Filled concentric target with a centred core label + leader callouts."""
    items = items_of(content)[:5]
    n = len(items) or 1
    c = Canvas(t)
    cx, cy = 340, MID
    rmax = 196
    for i in range(n):
        r = rmax * (1 - i / n)
        col = c.color(n - 1 - i)
        c.circle(cx, cy, r, fill=c.alpha(col, 0.85 - 0.12 * i))
    c.circle(cx, cy, 14, fill=c.p.bg)
    lx = 600
    ystep = (VBH - 120) / max(n, 1)
    for i in range(n):
        y = 80 + i * ystep
        col = c.color(i)
        c.line(cx + rmax * (1 - i / n) - 6, cy, lx - 30, y - 6,
               stroke=c.alpha(c.p.muted, 0.4), sw=1.5)
        c.text(lx, y, clip(items[i].get("label", ""), 30), size=16, weight=700,
               fill=c.p.text, anchor="start", family=c.famh)
        body = items[i].get("body")
        if body:
            c.textlines(lx, y + 20, wrap_words(body, 42, 2), size=12.5, lh=15,
                        weight=500, fill=c.p.muted, anchor="start")
    return c.svg()


def iceberg(content: dict, t: Theme) -> str:
    """Above/below the waterline — the visible 'tip' vs the hidden mass.
    items[0] = above; the rest = below."""
    items = items_of(content)[:5]
    c = Canvas(t)
    cx = 340
    water = 168
    p = t.palette
    c.add(f'<rect x="0" y="{water:.0f}" width="{VBW:.0f}" height="{VBH-water:.0f}" '
          f'fill="{c.alpha(p.secondary, 0.10)}"/>')
    c.line(0, water, VBW, water, stroke=c.alpha(p.secondary, 0.55), sw=2, dash="6 8")
    # tip
    tip = f"M{cx:.0f},40 L{cx+108:.0f},{water:.0f} L{cx-108:.0f},{water:.0f} Z"
    c.path(tip, fill=c.alpha(p.primary, 0.92))
    # submerged mass
    sub = (f"M{cx-108:.0f},{water:.0f} L{cx+108:.0f},{water:.0f} L{cx+150:.0f},{water+120:.0f} "
           f"L{cx+70:.0f},{VBH-40:.0f} L{cx-86:.0f},{VBH-46:.0f} L{cx-150:.0f},{water+96:.0f} Z")
    c.path(sub, fill=c.alpha(p.primary, 0.34))
    if items:
        c.textlines(cx, 116, wrap_words(items[0].get("label", "Visible"), 16, 2),
                    size=14, lh=17, weight=800, fill=c.on(p.primary), family=c.famh)
    lx = 600
    below = items[1:]
    ystep = (VBH - water - 40) / max(len(below), 1)
    for i, it in enumerate(below):
        y = water + 36 + i * ystep
        col = c.color(i + 1)
        c.circle(lx - 26, y - 5, 6, fill=col)
        c.text(lx, y, clip(it.get("label", ""), 30), size=15.5, weight=700,
               fill=p.text, anchor="start", family=c.famh)
        if it.get("body"):
            c.textlines(lx, y + 19, wrap_words(it["body"], 42, 2), size=12, lh=14,
                        weight=500, fill=p.muted, anchor="start")
    return c.svg()


# =================================================================== RELATIONAL
def orbit(content: dict, t: Theme) -> str:
    """A central hub with satellites on an elliptical orbit (solar system / ecosystem)."""
    items = items_of(content)[:6]
    sats = items[1:] if len(items) > 1 else items
    n = len(sats) or 1
    c = Canvas(t)
    cx, cy = VBW / 2, MID
    rx, ry = 330, 170
    c.add(f'<ellipse cx="{cx:.0f}" cy="{cy:.0f}" rx="{rx}" ry="{ry}" fill="none" '
          f'stroke="{c.alpha(c.p.muted, 0.4)}" stroke-width="1.5" stroke-dasharray="3 8"/>')
    # hub
    hub = items[0] if items else {"label": ""}
    c.circle(cx, cy, 62, fill=c.alpha(c.p.primary, 0.16), stroke=c.p.primary, sw=2.5)
    c.textlines(cx, cy + 2, wrap_words(hub.get("label", ""), 12, 2), size=15, lh=17,
                weight=800, fill=c.p.text, family=c.famh)
    for i, (x, y) in enumerate(ring_positions(n, cx, cy, rx, ry)):
        col = c.color(i + 1)
        c.circle(x, y, 40, fill=c.alpha(col, 0.16), stroke=col, sw=2.5)
        c.textlines(x, y + 2, wrap_words(sats[i].get("label", ""), 11, 2), size=12.5,
                    lh=15, weight=700, fill=c.p.text, family=c.famh)
    return c.svg()


def gears(content: dict, t: Theme) -> str:
    """Meshed gears — interlocking forces/systems."""
    items = items_of(content)[:4]
    n = len(items) or 1
    c = Canvas(t)
    xs = [x for x, _ in row_positions(n, 200, VBW - 200, MID)]
    rad = [78, 64, 70, 58]
    for i, x in enumerate(xs):
        col = c.color(i)
        r = rad[i % len(rad)]
        y = MID - 30 + (18 if i % 2 else -18)
        _gear(c, x, y, r, col)
        c.text(x, y + 6, str(i + 1), size=20, weight=800, fill=col, family=c.famh)
        c.textlines(x, MID + 130, wrap_words(items[i].get("label", ""), 16, 2), size=13.5,
                    lh=16, weight=700, fill=c.p.text, family=c.famh)
    return c.svg()


def _gear(c: Canvas, cx, cy, r, col, teeth=10):
    inner = r * 0.74
    pts = []
    for k in range(teeth * 2):
        ang = math.pi * k / teeth
        rr = r if k % 2 == 0 else inner
        pts.append(f"{cx + rr * math.cos(ang):.1f},{cy + rr * math.sin(ang):.1f}")
    c.add(f'<polygon points="{" ".join(pts)}" fill="{c.alpha(col, 0.18)}" '
          f'stroke="{col}" stroke-width="2.5" stroke-linejoin="round"/>')
    c.circle(cx, cy, inner * 0.42, fill="none", stroke=col, sw=2)


def infinity_loop(content: dict, t: Theme) -> str:
    """A figure-8 with the two lobes labelled (continuous / two-sided process)."""
    items = items_of(content)[:4]
    c = Canvas(t)
    cx, cy = VBW / 2, MID
    rx, ry = 150, 96
    lx, rxc = cx - 134, cx + 134
    p = t.palette
    d = (f"M{cx:.0f},{cy:.0f} C{cx-40:.0f},{cy-ry-40:.0f} {lx-rx:.0f},{cy-ry-40:.0f} "
         f"{lx-rx:.0f},{cy:.0f} C{lx-rx:.0f},{cy+ry+40:.0f} {cx-40:.0f},{cy+ry+40:.0f} {cx:.0f},{cy:.0f} "
         f"C{cx+40:.0f},{cy-ry-40:.0f} {rxc+rx:.0f},{cy-ry-40:.0f} {rxc+rx:.0f},{cy:.0f} "
         f"C{rxc+rx:.0f},{cy+ry+40:.0f} {cx+40:.0f},{cy+ry+40:.0f} {cx:.0f},{cy:.0f} Z")
    c.path(d, stroke=c.alpha(p.primary, 0.5), sw=26)
    c.path(d, stroke=p.primary, sw=3)
    for idx, (x, lab_default) in enumerate([(lx, "Side A"), (rxc, "Side B")]):
        if idx < len(items):
            it = items[idx]
            col = c.color(idx)
            c.circle(x, cy, 8, fill=col)
            c.textlines(x, cy + 2, wrap_words(it.get("label", lab_default), 13, 2), size=14.5,
                        lh=17, weight=800, fill=p.text, family=c.famh)
            if it.get("body"):
                c.textlines(x, cy + ry + 56, wrap_words(it["body"], 26, 2), size=12, lh=14,
                            weight=500, fill=p.muted)
    return c.svg()


def hub(content: dict, t: Theme) -> str:
    """A central node radiating to branches (mind-map / ideas) or converging
    into it (inputs). `dir`: 'out' (default) or 'in'."""
    items = items_of(content)[:6]
    n = len(items) or 1
    c = Canvas(t)
    direction = (content.get("dir") or "out").lower()
    cx, cy = VBW / 2, MID
    pos = ring_positions(n, cx, cy, 330, 168)
    centre = content.get("center") or content.get("title") or "Core"
    R = 64                       # centre circle radius
    hw, hh = 78, 26              # satellite box half-extents
    gap = 8                      # keep arrowheads off the text
    # connectors: from the circle EDGE to the box EDGE (not centre-to-centre), so
    # arrowheads land on the box border and never overlap the labels or the hub text.
    for i, (x, y) in enumerate(pos):
        col = c.color(i)
        dx, dy = x - cx, y - cy
        dist = math.hypot(dx, dy) or 1.0
        ux, uy = dx / dist, dy / dist
        sx, sy = cx + ux * (R + gap), cy + uy * (R + gap)          # just outside the hub circle
        ax, ay = abs(ux) or 1e-6, abs(uy) or 1e-6
        tb = min(hw / ax, hh / ay)                                  # box-centre → its boundary
        ex, ey = x - ux * (tb + gap), y - uy * (tb + gap)          # just outside the box edge
        if direction == "in":
            c.line(ex, ey, sx, sy, stroke=c.alpha(col, 0.6), sw=2.5, arrow=True)
        else:
            c.line(sx, sy, ex, ey, stroke=c.alpha(col, 0.6), sw=2.5, arrow=True)
    c.circle(cx, cy, R, fill=c.alpha(c.p.primary, 0.16), stroke=c.p.primary, sw=2.5)
    c.textlines(cx, cy + 2, wrap_words(centre, 13, 2), size=15, lh=18, weight=800,
                fill=c.p.text, family=c.famh)
    for i, (x, y) in enumerate(pos):
        col = c.color(i)
        c.rrect(x - hw, y - hh, hw * 2, hh * 2, 12, fill=c.alpha(col, 0.14), stroke=col, sw=1.8)
        c.textlines(x, y + 1, wrap_words(items[i].get("label", ""), 18, 2), size=13,
                    lh=15, weight=700, fill=c.p.text, family=c.famh)
    return c.svg()


# ====================================================================== COMPARE
def venn(content: dict, t: Theme) -> str:
    """2-3 overlapping circles with an overlap label. `style`: overlap | linear."""
    items = items_of(content)[:3]
    n = len(items) or 1
    c = Canvas(t)
    style = (content.get("style") or "overlap").lower()
    cy = MID
    if style == "linear" or n > 3:
        xs = [x for x, _ in row_positions(n, 220, VBW - 220, cy)]
        r = 120
        for i, x in enumerate(xs):
            col = c.color(i)
            c.circle(x, cy, r, fill=c.alpha(col, 0.5), stroke=col, sw=2)
            c.textlines(x, cy + 2, wrap_words(items[i].get("label", ""), 12, 2), size=14,
                        lh=17, weight=800, fill=c.on(c.mix(col, t.palette.bg, 0.5)), family=c.famh)
        return c.svg()
    r = 150
    if n <= 2:
        cxs = [VBW / 2 - 92, VBW / 2 + 92]
    else:
        cxs = [VBW / 2 - 100, VBW / 2 + 100]
        cy = MID - 60
    centres = []
    if n <= 2:
        centres = [(cxs[0], cy), (cxs[1], cy)][:n]
    else:
        centres = [(VBW / 2 - 105, MID - 70), (VBW / 2 + 105, MID - 70), (VBW / 2, MID + 70)]
    for i, (x, y) in enumerate(centres):
        col = c.color(i)
        c.circle(x, y, r, fill=c.alpha(col, 0.42), stroke=col, sw=2)
    for i, (x, y) in enumerate(centres):
        ox = -120 if i == 0 else (120 if i == 1 else 0)
        oy = 0 if n <= 2 else (-30 if i < 2 else 120)
        c.textlines(x + ox * 0.7, y + oy, wrap_words(items[i].get("label", ""), 13, 2),
                    size=14.5, lh=17, weight=800, fill=c.p.text, family=c.famh)
    overlap = content.get("overlap") or content.get("center")
    if overlap and n >= 2:
        mx = sum(x for x, _ in centres) / len(centres)
        my = sum(y for _, y in centres) / len(centres)
        c.textlines(mx, my, wrap_words(overlap, 14, 2), size=13, lh=16, weight=700,
                    fill=c.p.text, family=c.famh)
    return c.svg()


def versus(content: dict, t: Theme) -> str:
    """Two opposing panels split by a VS badge."""
    items = items_of(content)[:2]
    while len(items) < 2:
        items.append({"label": ""})
    c = Canvas(t)
    p = t.palette
    pad = 70
    pw = (VBW - 2 * pad - 70) / 2
    h = VBH - 100
    y = 50
    cols = [c.color(0), c.color(1)]
    for i in range(2):
        x = pad if i == 0 else pad + pw + 70
        col = cols[i]
        c.rrect(x, y, pw, h, 20, fill=c.alpha(col, 0.14), stroke=col, sw=2)
        c.textlines(x + pw / 2, y + 56, wrap_words(items[i].get("label", ""), 18, 2), size=20,
                    lh=24, weight=800, fill=col, family=c.famh)
        body = items[i].get("body")
        if body:
            c.textlines(x + pw / 2, y + 130, wrap_words(body, 30, 5), size=14, lh=20,
                        weight=500, fill=p.text)
    bx, by = VBW / 2, MID
    c.circle(bx, by, 42, fill=p.primary)
    c.text(bx, by + 8, "VS", size=26, weight=800, fill=c.on(p.primary), family=c.famh)
    return c.svg()


def quadrant(content: dict, t: Theme) -> str:
    """A 2x2 matrix. items map to quadrants by `q` (0=TL,1=TR,2=BR,3=BL) or order.
    Axis labels via content.axes = {x:[low,high], y:[low,high]}."""
    items = items_of(content)[:4]
    c = Canvas(t)
    p = t.palette
    x0, y0, x1, y1 = 150, 50, VBW - 70, VBH - 60
    mx, my = (x0 + x1) / 2, (y0 + y1) / 2
    quads = [(x0, y0, mx, my), (mx, y0, x1, my), (mx, my, x1, y1), (x0, my, mx, y1)]
    for i, (qx0, qy0, qx1, qy1) in enumerate(quads):
        col = c.color(i)
        c.rrect(qx0 + 4, qy0 + 4, qx1 - qx0 - 8, qy1 - qy0 - 8, 12, fill=c.alpha(col, 0.10))
    c.line(mx, y0, mx, y1, stroke=c.alpha(p.text, 0.3), sw=2, arrow=False)
    c.line(x0, my, x1, my, stroke=c.alpha(p.text, 0.3), sw=2, arrow=False)
    for i, it in enumerate(items):
        q = it.get("q", i) % 4
        qx0, qy0, qx1, qy1 = quads[q]
        col = c.color(q)
        cx, cy = (qx0 + qx1) / 2, (qy0 + qy1) / 2
        c.textlines(cx, cy, wrap_words(it.get("label", ""), 18, 3), size=15, lh=18,
                    weight=700, fill=p.text, family=c.famh)
    axes = content.get("axes") or {}
    xa, ya = axes.get("x") or ["", ""], axes.get("y") or ["", ""]
    c.text(x0 - 8, my, clip(ya[0] if len(ya) > 0 else "", 0) or "", size=12, fill=p.muted)
    if len(ya) > 1:
        c.text((x0 + x1) / 2, y0 - 16, clip(ya[1], 40), size=12.5, weight=600, fill=p.muted)
        c.text((x0 + x1) / 2, y1 + 30, clip(ya[0], 40), size=12.5, weight=600, fill=p.muted)
    if len(xa) > 1:
        c.add(f'<g transform="rotate(-90 {x0-30:.0f} {my:.0f})">')
        c.text(x0 - 30, my, clip(xa[1], 36), size=12.5, weight=600, fill=p.muted)
        c.add('</g>')
    return c.svg()


# =================================================================== STRUCTURAL
def layers(content: dict, t: Theme) -> str:
    """Stacked isometric slabs — a layered stack / building / tech stack."""
    items = items_of(content)[:5]
    n = len(items) or 1
    c = Canvas(t)
    cx = 340
    w, depth = 300, 56
    sh = min(64, (VBH - 120 - depth) / n)
    gap = 14
    top0 = 70
    for i in range(n):
        col = c.color(i)
        y = top0 + (n - 1 - i) * (sh + gap)             # draw bottom→top
        # iso slab: top parallelogram + front face
        top = (f"M{cx:.0f},{y:.0f} L{cx+w/2:.0f},{y+depth/2:.0f} L{cx:.0f},{y+depth:.0f} "
               f"L{cx-w/2:.0f},{y+depth/2:.0f} Z")
        c.path(top, fill=c.alpha(col, 0.92))
        front = (f"M{cx-w/2:.0f},{y+depth/2:.0f} L{cx:.0f},{y+depth:.0f} L{cx:.0f},{y+depth+sh*0.5:.0f} "
                 f"L{cx-w/2:.0f},{y+depth/2+sh*0.5:.0f} Z")
        c.path(front, fill=c.alpha(col, 0.6))
        rightf = (f"M{cx:.0f},{y+depth:.0f} L{cx+w/2:.0f},{y+depth/2:.0f} "
                  f"L{cx+w/2:.0f},{y+depth/2+sh*0.5:.0f} L{cx:.0f},{y+depth+sh*0.5:.0f} Z")
        c.path(rightf, fill=c.alpha(col, 0.75))
        # label callout to the right
        ly = y + depth / 2
        c.line(cx + w / 2, ly, 640, ly, stroke=c.alpha(c.p.muted, 0.4), sw=1.5)
        c.text(656, ly + 5, clip(items[i].get("label", ""), 30), size=15, weight=700,
               fill=c.p.text, anchor="start", family=c.famh)
    return c.svg()


def funnel3d(content: dict, t: Theme) -> str:
    """A tapering funnel of stacked bands (conversion / filtering), 3D lip."""
    items = items_of(content)[:5]
    n = len(items) or 1
    c = Canvas(t)
    top, gap = 56, 12
    bh = min(78, (VBH - 2 * top - gap * (n - 1)) / n)
    cx = VBW / 2
    wtop, wbot = 560, 200
    for i in range(n):
        y = top + i * (bh + gap)
        w0 = wtop - (wtop - wbot) * (i / n)
        w1 = wtop - (wtop - wbot) * ((i + 1) / n)
        col = c.color(i)
        band = (f"M{cx-w0/2:.0f},{y:.0f} L{cx+w0/2:.0f},{y:.0f} L{cx+w1/2:.0f},{y+bh:.0f} "
                f"L{cx-w1/2:.0f},{y+bh:.0f} Z")
        c.path(band, fill=c.alpha(col, 0.9))
        c.add(f'<ellipse cx="{cx:.0f}" cy="{y:.0f}" rx="{w0/2:.0f}" ry="9" fill="{c.alpha(col,0.55)}"/>')
        c.text(cx, y + bh / 2 + 6, clip(items[i].get("label", ""), int(w1 / 8)), size=15,
               weight=700, fill=c.on(col), family=c.famh)
        val = items[i].get("value", "")
        if val not in (None, ""):
            c.text(cx + w0 / 2 + 30, y + bh / 2 + 6, str(val), size=16, weight=800,
                   fill=col, anchor="start", family=c.famh)
    return c.svg()


def pyramid3d(content: dict, t: Theme) -> str:
    """A 3D pyramid sliced into layers, apex-first, labels to the right."""
    items = items_of(content)[:5]
    n = len(items) or 1
    c = Canvas(t)
    cx = 350
    apex_y, base_y = 60, VBH - 70
    H = base_y - apex_y
    base_half = 230
    for i in range(n):
        col = c.color(i)
        y0 = apex_y + H * (i / n)
        y1 = apex_y + H * ((i + 1) / n)
        w0 = base_half * (i / n)
        w1 = base_half * ((i + 1) / n)
        face = (f"M{cx-w0:.0f},{y0:.0f} L{cx+w0:.0f},{y0:.0f} L{cx+w1:.0f},{y1:.0f} "
                f"L{cx-w1:.0f},{y1:.0f} Z")
        c.path(face, fill=c.alpha(col, 0.9), stroke=t.palette.bg, sw=2)
        ly = (y0 + y1) / 2
        c.line(cx + w1, ly, 640, ly, stroke=c.alpha(c.p.muted, 0.4), sw=1.5)
        c.text(656, ly - 2, clip(items[i].get("label", ""), 30), size=15, weight=700,
               fill=c.p.text, anchor="start", family=c.famh)
        if items[i].get("body"):
            c.textlines(656, ly + 16, wrap_words(items[i]["body"], 40, 1), size=12, lh=14,
                        weight=500, fill=c.p.muted, anchor="start")
    return c.svg()


def puzzle(content: dict, t: Theme) -> str:
    """Interlocking puzzle pieces in a row — parts that fit together."""
    items = items_of(content)[:4]
    n = len(items) or 1
    c = Canvas(t)
    pad = 80
    pw = (VBW - 2 * pad) / n
    ph = 200
    y = MID - ph / 2
    knob = 26
    for i in range(n):
        x = pad + i * pw
        col = c.color(i)
        right_out = i < n - 1
        left_in = i > 0
        d = _puzzle_path(x, y, pw, ph, knob, left_in, right_out)
        c.path(d, fill=c.alpha(col, 0.85), stroke=t.palette.bg, sw=3)
        c.textlines(x + pw / 2, y + ph / 2, wrap_words(items[i].get("label", ""),
                    max(8, int(pw / 9)), 3), size=15, lh=18, weight=700,
                    fill=c.on(col), family=c.famh)
    return c.svg()


def _puzzle_path(x, y, w, h, k, left_in, right_out):
    cy = y + h / 2
    d = [f"M{x:.0f},{y:.0f}"]
    # top edge
    d.append(f"L{x+w:.0f},{y:.0f}")
    # right edge with optional outward knob
    if right_out:
        d.append(f"L{x+w:.0f},{cy-k:.0f}")
        d.append(f"q{k*1.2:.0f},{k:.0f} 0,{k*2:.0f}")
        d.append(f"L{x+w:.0f},{y+h:.0f}")
    else:
        d.append(f"L{x+w:.0f},{y+h:.0f}")
    # bottom
    d.append(f"L{x:.0f},{y+h:.0f}")
    # left edge with optional inward notch
    if left_in:
        d.append(f"L{x:.0f},{cy+k:.0f}")
        d.append(f"q{k*1.2:.0f},{-k:.0f} 0,{-k*2:.0f}")
        d.append(f"L{x:.0f},{y:.0f}")
    else:
        d.append(f"L{x:.0f},{y:.0f}")
    d.append("Z")
    return " ".join(d)


def swoosh(content: dict, t: Theme) -> str:
    """A big sweeping arc rising to a goal, with milestone labels along it."""
    items = items_of(content)[:5]
    n = len(items) or 1
    c = Canvas(t)
    p = t.palette
    x0, y0 = 90, VBH - 70
    x1, y1 = VBW - 110, 80
    d = f"M{x0},{y0} C{(x0+x1)/2:.0f},{y0:.0f} {x0:.0f},{y1:.0f} {x1},{y1}"
    c.path(d, stroke=c.alpha(p.primary, 0.5), sw=22)
    c.path(d, stroke=p.primary, sw=3, arrow=True)
    # sample milestone points along the curve (approx by t on cubic)
    def cubic(tt):
        mxa, mya = (x0 + x1) / 2, y0
        mxb, myb = x0, y1
        u = 1 - tt
        bx = u**3 * x0 + 3 * u**2 * tt * mxa + 3 * u * tt**2 * mxb + tt**3 * x1
        by = u**3 * y0 + 3 * u**2 * tt * mya + 3 * u * tt**2 * myb + tt**3 * y1
        return bx, by
    for i in range(n):
        tt = (i + 0.5) / n
        x, y = cubic(tt)
        col = c.color(i)
        c.circle(x, y, 11, fill=col, stroke=p.bg, sw=3)
        below = y > MID
        _node_label(c, x, y, items[i], below=not below, gap=24, w=170)
    return c.svg()


def diamonds(content: dict, t: Theme) -> str:
    """A diagonal cascade of diamonds (milestones / value chain)."""
    items = items_of(content)[:5]
    n = len(items) or 1
    c = Canvas(t)
    xs = [x for x, _ in row_positions(n, 150, VBW - 150, 0)]
    for i, x in enumerate(xs):
        y = 110 + (VBH - 220) * (i / (n - 1) if n > 1 else 0)
        col = c.color(i)
        if i < n - 1:
            nx = xs[i + 1]
            ny = 110 + (VBH - 220) * ((i + 1) / (n - 1) if n > 1 else 0)
            c.line(x, y, nx, ny, stroke=c.alpha(c.p.muted, 0.45), sw=2, dash="3 7")
        c.diamond(x, y, 46, fill=c.alpha(col, 0.9))
        c.text(x, y + 6, str(i + 1), size=18, weight=800, fill=c.on(col), family=c.famh)
        side = "start" if i % 2 == 0 else "end"
        ox = 64 if i % 2 == 0 else -64
        c.text(x + ox, y - 2, clip(items[i].get("label", ""), 22), size=14.5, weight=700,
               fill=c.p.text, anchor=side, family=c.famh)
        if items[i].get("body"):
            c.textlines(x + ox, y + 18, wrap_words(items[i]["body"], 28, 2), size=12, lh=14,
                        weight=500, fill=c.p.muted, anchor=side)
    return c.svg()


# ===================================================================== FRAMEWORKS
def bullet(content: dict, t: Theme) -> str:
    """Progress-to-target bars: a thin measure bar in a faint track + a target tick."""
    items = items_of(content)[:6]
    n = len(items) or 1
    c = Canvas(t)
    top = 46
    rh = min(64, (VBH - 2 * top) / n)
    gmax = content.get("max") or max(
        [it.get("max") or 0 for it in items] + [it.get("value", 0) or 0 for it in items]
        + [it.get("target", 0) or 0 for it in items] + [1])
    tx0, tx1 = 300, VBW - 150
    full = tx1 - tx0
    for i, it in enumerate(items):
        ry = top + i * rh
        m = it.get("max") or gmax or 1
        c.text(40, ry + rh * 0.5 + 5, clip(it.get("label", ""), 24), size=15, weight=700,
               anchor="start", fill=c.p.text, family=c.famh)
        bhh = min(26, rh * 0.42); bary = ry + rh * 0.5 - bhh / 2
        bands = it.get("bands")
        if isinstance(bands, list) and bands:
            for j, b in enumerate(sorted([float(x) for x in bands], reverse=True)):
                c.rrect(tx0, bary, full * min(1, b / m), bhh, bhh / 2,
                        fill=c.alpha(c.mix(c.p.muted, c.p.text, j * 0.14), 0.10 + 0.05 * j))
        else:
            c.rrect(tx0, bary, full, bhh, bhh / 2, fill=c.alpha(c.p.muted, 0.14))
        vbh = bhh * 0.5
        frac = max(0, min(1, (it.get("value", 0) or 0) / m))
        c.rrect(tx0, bary + (bhh - vbh) / 2, full * frac, vbh, vbh / 2, fill=c.color(i))
        tgt = it.get("target")
        if tgt is not None:
            tx = tx0 + full * max(0, min(1, tgt / m))
            c.line(tx, bary - 6, tx, bary + bhh + 6, stroke=c.p.text, sw=3)
        c.text(tx1 + 16, bary + bhh / 2 + 5, str(it.get("value", "")), size=15, weight=800,
               anchor="start", fill=c.color(i), family=c.famh)
    return c.svg()


_SWOT_COLORS = ["#16C784", "#F5A524", "#3B82F6", "#FF6B6B"]


def swot(content: dict, t: Theme) -> str:
    """Four titled, colour-coded panels (Strengths/Weaknesses/Opportunities/Threats)."""
    items = items_of(content)[:4]
    while len(items) < 4:
        items.append({"label": "", "points": []})
    c = Canvas(t)
    gx, gy, gap = 70, 36, 22
    pw = (VBW - 2 * gx - gap) / 2
    ph = (VBH - 2 * gy - gap) / 2
    order = [(0, 0), (1, 0), (0, 1), (1, 1)]
    for i, it in enumerate(items):
        col = _SWOT_COLORS[i]
        cc, rr = order[it.get("q", i) % 4] if isinstance(it.get("q"), int) else order[i]
        px = gx + cc * (pw + gap); py = gy + rr * (ph + gap)
        c.rrect(px, py, pw, ph, 16, fill=c.alpha(col, 0.12), stroke=col, sw=2)
        c.rrect(px, py, pw, 40, 12, fill=col)
        c.text(px + 18, py + 27, clip(it.get("label", ""), 26), size=16, weight=800,
               anchor="start", fill=c.on(col), family=c.famh)
        pts = it.get("points")
        byo = py + 60
        if isinstance(pts, list) and pts:
            for j, pt in enumerate(pts[:4]):
                c.circle(px + 22, byo + 4 + j * 24, 3, fill=col)
                c.text(px + 36, byo + 8 + j * 24, clip(str(pt), int((pw - 60) / 7.0)), size=12.5,
                       weight=500, anchor="start", fill=c.p.text)
        elif it.get("body"):
            c.textlines(px + pw / 2, byo + 8, wrap_words(it["body"], int(pw / 7.0), 4), size=13,
                        lh=17, weight=500, fill=c.p.text)
    return c.svg()


def gauge(content: dict, t: Theme) -> str:
    """A semicircular dial: value vs min/max with an optional target tick."""
    items = items_of(content)
    first = items[0] if items else {}
    val = first.get("value", content.get("value", 0))
    vmin = content.get("min", first.get("min", 0))
    vmax = first.get("max") or content.get("max") or 100
    target = first.get("target", content.get("target"))
    label = first.get("label") or content.get("label", "")
    c = Canvas(t)
    cx, cy, r, tw = VBW / 2, 330, 200, 34

    def pt(frac, rad=r):
        th = math.radians(180 + 180 * frac)
        return (cx + rad * math.cos(th), cy + rad * math.sin(th))
    x0, y0 = pt(0); x1, y1 = pt(1)
    c.path(f"M{x0:.1f},{y0:.1f} A{r},{r} 0 0,1 {x1:.1f},{y1:.1f}", stroke=c.alpha(c.p.muted, 0.18), sw=tw)
    rng = (vmax - vmin) or 1
    vf = max(0, min(1, (val - vmin) / rng))
    xv, yv = pt(vf)
    if vf > 0.001:
        # arc colour reflects how hot the reading is (cold->hot perceptual ramp)
        from .assets import heat_ramp
        c.path(f"M{x0:.1f},{y0:.1f} A{r},{r} 0 0,1 {xv:.1f},{yv:.1f}",
               stroke=heat_ramp(vf, c.p.dark), sw=tw)
    if target is not None:
        tf = max(0, min(1, (target - vmin) / rng))
        ix, iy = pt(tf, r - tw / 2 - 4); ox, oy = pt(tf, r + tw / 2 + 4)
        c.line(ix, iy, ox, oy, stroke=c.p.text, sw=3)
    vs = str(val)
    c.text(cx, cy - 26, vs, size=54 if len(vs) <= 4 else 40, weight=800, fill=c.p.text, family=c.famh)
    if label:
        c.text(cx, cy + 8, clip(label, 30), size=15, fill=c.p.muted)
    c.text(x0, cy + 26, str(vmin), size=12, fill=c.p.muted)
    c.text(x1, cy + 26, str(vmax), size=12, fill=c.p.muted)
    return c.svg()


def _flatten_tree(node, parent=-1, out=None):
    out = [] if out is None else out
    idx = len(out)
    out.append({"label": node.get("label", ""), "body": node.get("role") or node.get("body", ""),
                "parent": parent})
    for ch in node.get("children", []) or []:
        _flatten_tree(ch, idx, out)
    return out


def org(content: dict, t: Theme) -> str:
    """A top-down hierarchy tree (flat items + `parent` index, or a nested `tree`)."""
    items = items_of(content)[:12]
    if (not items or not any("parent" in it for it in items)) and isinstance(content.get("tree"), dict):
        items = _flatten_tree(content["tree"])[:12]
    c = Canvas(t)
    if not items:
        return c.svg()
    nodes, maxd, children = tree_layout(items)
    pad = 60; usable = VBW - 2 * pad
    ytop = 56; rowh = min(150, (VBH - 2 * 56) / (maxd + 1))
    leaves = sum(1 for i in range(len(items)) if not children[i]) or 1
    bw = min(usable / leaves * 0.9, 190); bh = 54
    def CX(i): return pad + nodes[i]["x"] * usable
    def CY(i): return ytop + nodes[i]["depth"] * rowh + rowh / 2
    for i, it in enumerate(items):                       # connectors first (elbow)
        par = it.get("parent", -1)
        if isinstance(par, int) and 0 <= par < len(items) and par != i:
            pcx, pcy = CX(par), CY(par); ccx, ccy = CX(i), CY(i)
            midy = pcy + bh / 2 + (rowh - bh) / 2
            c.path(f"M{pcx:.1f},{pcy+bh/2:.1f} V{midy:.1f} H{ccx:.1f} V{ccy-bh/2:.1f}",
                   stroke=c.alpha(c.p.muted, 0.6), sw=2)
    for i, it in enumerate(items):
        col = c.color(nodes[i]["depth"]); cx, cy = CX(i), CY(i)
        c.rrect(cx - bw / 2, cy - bh / 2, bw, bh, 12, fill=c.alpha(col, 0.14), stroke=col, sw=2)
        role = it.get("body") or it.get("role")
        c.text(cx, cy - (4 if role else -5), clip(it.get("label", ""), int(bw / 8)), size=14,
               weight=700, fill=c.p.text, family=c.famh)
        if role:
            c.text(cx, cy + 15, clip(str(role), int(bw / 7)), size=11, weight=500, fill=c.p.muted)
    return c.svg()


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

# Gamma's many names → our canonical kinds (so the agent can use either).
ALIASES = {
    "minimal_road": "road", "semicircle_road": "road", "semi_circle_road": "road",
    "signs": "road", "process_road": "road",
    "target": "bullseye",
    "concentric_circles": "concentric", "nested_diamond": "concentric",
    "linear_venn": "venn", "linear_venn_filled": "venn", "venn_diagram": "venn",
    "connected_circles": "cluster", "packed_circles": "cluster", "bubble_cluster": "cluster",
    "solar_system": "orbit", "isometric_globe": "orbit", "globe": "orbit",
    "pinwheel": "gears",
    "ideas": "hub", "inputs": "hub", "mindmap": "hub",
    "ribbon_arrows": "arrows", "square_arrows": "arrows", "chevrons": "arrows",
    "slope": "steps", "staircase": "steps",
    "pillar": "pillars",
    "isometric_building": "layers", "isometric_dashed_squares": "layers",
    "stack": "layers", "building": "layers",
    "funnel_3d": "funnel3d", "minimal_funnel": "funnel3d", "funnel": "funnel3d",
    "pyramid_3d": "pyramid3d",
    "hot_air_balloons": "bubbles", "balloons": "bubbles",
    "progress": "bullet", "progress_bar": "bullet", "target_bar": "bullet",
    "dial": "gauge", "speedometer": "gauge", "meter": "gauge",
    "orgchart": "org", "org_chart": "org", "tree": "org", "hierarchy": "org",
    "swot_analysis": "swot",
}


def resolve(kind: str) -> str:
    k = (kind or "").strip().lower().replace("-", "_").replace(" ", "_")
    if k in KINDS:
        return k
    return ALIASES.get(k, "")


def render(kind: str, content: dict, theme: Theme) -> str:
    canonical = resolve(kind)
    fn = KINDS.get(canonical)
    if not fn:
        return ('<div style="color:var(--muted);font-size:14px;text-align:center;'
                'padding:40px">diagram type not available</div>')
    try:
        return fn(content, theme)
    except (KeyError, IndexError, TypeError, ValueError, ZeroDivisionError):
        return ('<div style="color:var(--muted);font-size:14px;text-align:center;'
                'padding:40px">diagram data unavailable</div>')
