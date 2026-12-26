"""
Shared toolkit for the `diagram` archetype — the visual-vocabulary layer.

Every Gamma-style conceptual graphic (roads, chains, concentric rings, venns,
orbits, gears, pyramids, quadrants, …) is built from the SAME small set of
primitives defined here, so the whole family shares one coherent aesthetic and
no two diagrams reinvent geometry, colour or type.

There are two rendering targets:
  * HTML  — primitives emit inline-SVG strings (the max-beauty path).
  * PPTX  — geometry helpers return positions; diagrams_pptx draws native shapes.

`diagram_kit` itself stays free of python-pptx so it can be imported anywhere.
"""
from __future__ import annotations

import html as _html
import math

from .theme import Theme, hex_to_rgb, with_alpha

# Standard SVG canvas for HTML diagrams (matches the cycle archetype's box so
# all diagrams scale identically inside `.diagram-wrap`).
VBW, VBH = 1000.0, 480.0


# ---------------------------------------------------------------- text helpers
def esc(s) -> str:
    return _html.escape(str(s if s is not None else ""))


def clip(s, n: int) -> str:
    s = str(s or "")
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


def wrap_words(s: str, per_line: int, max_lines: int) -> list[str]:
    """Greedy word-wrap into <= max_lines lines of <= per_line chars; the last
    line gets an ellipsis if text remains. Deterministic (no font metrics)."""
    words = str(s or "").split()
    lines: list[str] = []
    cur = ""
    for w in words:
        cand = (cur + " " + w).strip()
        if len(cand) <= per_line:
            cur = cand
        else:
            if cur:
                lines.append(cur)
            cur = w
            if len(lines) == max_lines:
                break
    if cur and len(lines) < max_lines:
        lines.append(cur)
    if lines and (len(" ".join(words)) > len(" ".join(lines))):
        last = lines[-1]
        lines[-1] = (last[: per_line - 1].rstrip() + "…") if len(last) >= per_line - 1 else last + "…"
    return lines or [""]


# --------------------------------------------------------------- colour helpers
def cycle(t: Theme) -> list[str]:
    """A categorical colour ramp (theme accents first) for multi-node diagrams."""
    p = t.palette
    return [p.primary, p.secondary, "#F5A524", "#16C784", "#FF6B6B", "#A78BFA",
            "#22D3EE", "#FB7185"]


def alpha(hex_color: str, a: float) -> str:
    return with_alpha(hex_color, a)


def mix(a: str, b: str, t: float) -> str:
    """Blend hex a→b by fraction t (0..1) → hex."""
    ar, ag, ab = hex_to_rgb(a)
    br, bg, bb = hex_to_rgb(b)
    return "#%02X%02X%02X" % (round(ar + (br - ar) * t),
                              round(ag + (bg - ag) * t),
                              round(ab + (bb - ab) * t))


def tint(hex_color: str, t: Theme, t_amt: float = 0.5) -> str:
    """Push a colour toward the slide background (for soft fills)."""
    return mix(hex_color, t.palette.bg, t_amt)


def on(hex_color: str) -> str:
    """Readable text colour (#fff / #111) for a filled chip of `hex_color`.
    Tolerates rgb()/rgba() input (alpha ignored) so callers can pass any fill."""
    s = str(hex_color).strip()
    if s.startswith("rgb"):
        nums = [float(x) for x in s[s.find("(") + 1:s.find(")")].split(",")[:3]]
        r, g, b = (int(n) for n in nums)
    else:
        r, g, b = hex_to_rgb(s)
    return "#111418" if (0.299 * r + 0.587 * g + 0.114 * b) > 150 else "#FFFFFF"


# ----------------------------------------------------------------- SVG canvas
class Canvas:
    """Accumulates SVG fragments inside the standard viewBox. Diagram functions
    use the drawing helpers below and finish with `.svg()`."""

    def __init__(self, t: Theme, w: float = VBW, h: float = VBH):
        self.t = t
        self.p = t.palette
        self.w, self.h = w, h
        self.fam = t.fonts.body_web
        self.famh = t.fonts.heading_web
        self.cc = cycle(t)
        self._defs: list[str] = []
        self._body: list[str] = []
        self._mk_arrow = False

    # -- raw ---------------------------------------------------------------
    def add(self, frag: str):
        self._body.append(frag)
        return self

    def defs(self, frag: str):
        self._defs.append(frag)
        return self

    def color(self, i: int) -> str:
        return self.cc[i % len(self.cc)]

    # colour convenience (delegate to module helpers) ----------------------
    def alpha(self, hex_color: str, a: float) -> str:
        return alpha(hex_color, a)

    def mix(self, a: str, b: str, tt: float) -> str:
        return mix(a, b, tt)

    def on(self, hex_color: str) -> str:
        return on(hex_color)

    def tint(self, hex_color: str, tt: float = 0.5) -> str:
        return tint(hex_color, self.t, tt)

    # -- shapes ------------------------------------------------------------
    def circle(self, cx, cy, r, *, fill="none", stroke=None, sw=2.5, opacity=1.0):
        s = f' stroke="{stroke}" stroke-width="{sw}"' if stroke else ""
        self.add(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="{fill}" '
                 f'opacity="{opacity}"{s}/>')
        return self

    def rrect(self, x, y, w, h, r=14, *, fill="none", stroke=None, sw=2.0, opacity=1.0):
        s = f' stroke="{stroke}" stroke-width="{sw}"' if stroke else ""
        self.add(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" '
                 f'rx="{r}" fill="{fill}" opacity="{opacity}"{s}/>')
        return self

    def diamond(self, cx, cy, rx, ry=None, *, fill="none", stroke=None, sw=2.0, opacity=1.0):
        ry = ry if ry is not None else rx
        s = f' stroke="{stroke}" stroke-width="{sw}"' if stroke else ""
        pts = f"{cx:.1f},{cy-ry:.1f} {cx+rx:.1f},{cy:.1f} {cx:.1f},{cy+ry:.1f} {cx-rx:.1f},{cy:.1f}"
        self.add(f'<polygon points="{pts}" fill="{fill}" opacity="{opacity}"{s}/>')
        return self

    def path(self, d, *, fill="none", stroke=None, sw=2.5, opacity=1.0, dash=None, arrow=False):
        s = f' stroke="{stroke}" stroke-width="{sw}"' if stroke else ""
        da = f' stroke-dasharray="{dash}"' if dash else ""
        am = ' marker-end="url(#dg-arrow)"' if arrow else ""
        if arrow:
            self._mk_arrow = True
        self.add(f'<path d="{d}" fill="{fill}" opacity="{opacity}"{s}{da}{am} '
                 f'stroke-linecap="round" stroke-linejoin="round"/>')
        return self

    def line(self, x0, y0, x1, y1, *, stroke=None, sw=2.5, opacity=1.0, dash=None, arrow=False):
        return self.path(f"M{x0:.1f},{y0:.1f} L{x1:.1f},{y1:.1f}", stroke=stroke or self.p.muted,
                         sw=sw, opacity=opacity, dash=dash, arrow=arrow)

    def chevron(self, x, y, w, h, notch, *, fill="none", stroke=None, sw=0.0, opacity=1.0):
        """A right-pointing arrow block, top-left at (x,y)."""
        d = (f"M{x:.1f},{y:.1f} L{x+w-notch:.1f},{y:.1f} L{x+w:.1f},{y+h/2:.1f} "
             f"L{x+w-notch:.1f},{y+h:.1f} L{x:.1f},{y+h:.1f} L{x+notch:.1f},{y+h/2:.1f} Z")
        s = f' stroke="{stroke}" stroke-width="{sw}"' if stroke else ""
        self.add(f'<path d="{d}" fill="{fill}" opacity="{opacity}"{s} stroke-linejoin="round"/>')
        return self

    # -- type --------------------------------------------------------------
    def text(self, x, y, s, *, size=15, fill=None, weight=600, anchor="middle",
             family=None, opacity=1.0, upper=False):
        fill = fill or self.p.text
        family = family or self.fam
        txt = esc(s).upper() if upper else esc(s)
        sp = ' letter-spacing="1.3"' if upper else ""
        self.add(f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" '
                 f'text-anchor="{anchor}" font-weight="{weight}" font-family="{family}" '
                 f'opacity="{opacity}"{sp}>{txt}</text>')
        return self

    def textlines(self, x, y, lines, *, size=13, lh=None, fill=None, weight=500,
                  anchor="middle", family=None, opacity=1.0):
        lh = lh if lh is not None else size * 1.25
        for j, ln in enumerate(lines):
            self.text(x, y + j * lh, ln, size=size, fill=fill, weight=weight,
                      anchor=anchor, family=family, opacity=opacity)
        return self

    # -- finish ------------------------------------------------------------
    def svg(self) -> str:
        defs = list(self._defs)
        if self._mk_arrow:
            defs.append(
                f'<marker id="dg-arrow" markerWidth="9" markerHeight="9" refX="6.5" '
                f'refY="3" orient="auto"><path d="M0,0 L7,3 L0,6 Z" fill="{self.p.muted}"/></marker>')
        defs_s = f"<defs>{''.join(defs)}</defs>" if defs else ""
        return (f'<svg viewBox="0 0 {self.w:.0f} {self.h:.0f}" width="100%" height="100%" '
                f'preserveAspectRatio="xMidYMid meet" font-family="{self.fam}">'
                f'{defs_s}{"".join(self._body)}</svg>')


# ---------------------------------------------------------------- geometry math
def ring_positions(n: int, cx: float, cy: float, rx: float, ry: float,
                   start_deg: float = -90.0) -> list[tuple[float, float]]:
    """N points evenly spaced on an ellipse, clockwise from `start_deg`."""
    out = []
    for i in range(n):
        a = math.radians(start_deg + i * 360.0 / max(n, 1))
        out.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
    return out


def row_positions(n: int, x0: float, x1: float, y: float) -> list[tuple[float, float]]:
    """N points evenly spaced across [x0, x1] at height y."""
    if n <= 1:
        return [((x0 + x1) / 2, y)]
    return [(x0 + (x1 - x0) * i / (n - 1), y) for i in range(n)]


# ---------------------------------------------------------------- Harvey balls
def harvey_level(v):
    """Map a comparison-cell value to a Harvey-ball fill level 0..4, or None if
    the cell is not a rating (so it falls through to text/check/x). MUST test
    `is True/False` by identity first — isinstance(True, int) is True in Python."""
    if v is True or v is False:
        return None
    if isinstance(v, int):
        return v if 0 <= v <= 4 else None
    if isinstance(v, float):
        if 0.0 <= v <= 1.0:
            return round(v * 4)
        return None
    return None


def harvey_cell_svg(level: int, *, fill: str, empty: str) -> str:
    """A self-contained 26x26 Harvey-ball SVG (empty ring + clockwise pie wedge)
    for a comparison table cell. level in 0..4."""
    level = max(0, min(4, int(level)))
    parts = ["<svg width='26' height='26' viewBox='0 0 24 24'>",
             f"<circle cx='12' cy='12' r='9' fill='none' stroke='{empty}' stroke-width='2'/>"]
    if level >= 4:
        parts.append(f"<circle cx='12' cy='12' r='9' fill='{fill}'/>")
    elif level > 0:
        theta = level * math.pi / 2
        ex = 12 + 9 * math.sin(theta); ey = 12 - 9 * math.cos(theta)
        large = 1 if level >= 3 else 0
        parts.append(f"<path d='M12 12 L12 3 A9 9 0 {large} 1 {ex:.2f} {ey:.2f} Z' fill='{fill}'/>")
    parts.append("</svg>")
    return "".join(parts)


# ---------------------------------------------------------------- tree layout
def tree_layout(items: list[dict]):
    """Leaf-count width allocation for an org/hierarchy tree built from a FLAT
    items list where each item may carry `parent` (index, -1/None = root).
    Returns (nodes, maxdepth, children) where nodes[i] = {depth, x (0..1 centre)}."""
    n = len(items)
    children = {i: [] for i in range(n)}
    roots = []
    for i, it in enumerate(items):
        par = it.get("parent", -1)
        if isinstance(par, int) and 0 <= par < n and par != i:
            children[par].append(i)
        else:
            roots.append(i)
    leaf = {}

    def count(i, seen):
        if i in seen:
            return 1
        seen = seen | {i}
        kids = [c for c in children[i] if c not in seen]
        leaf[i] = sum(count(c, seen) for c in kids) if kids else 1
        return leaf[i]
    for r in roots:
        count(r, set())
    total = sum(leaf.get(r, 1) for r in roots) or 1
    depth, x = {}, {}
    cursor = [0.0]

    def assign(i, d, seen):
        if i in seen:
            return
        seen = seen | {i}
        depth[i] = d
        kids = [c for c in children[i] if c not in seen]
        if not kids:
            x[i] = (cursor[0] + 0.5) / total; cursor[0] += 1
        else:
            for c in kids:
                assign(c, d + 1, seen)
            x[i] = (x[kids[0]] + x[kids[-1]]) / 2
    for r in roots:
        assign(r, 0, set())
    maxd = max(depth.values()) if depth else 0
    nodes = [{"depth": depth.get(i, 0), "x": x.get(i, 0.5)} for i in range(n)]
    return nodes, maxd, children


def items_of(content: dict) -> list[dict]:
    """Normalize the diagram's items list — each item a dict with at least a
    label. Accepts bare strings too (coerced to {'label': s})."""
    raw = content.get("items") or content.get("nodes") or content.get("steps") or []
    out = []
    for it in raw:
        if isinstance(it, str):
            out.append({"label": it})
        elif isinstance(it, dict):
            out.append(it)
    return out
