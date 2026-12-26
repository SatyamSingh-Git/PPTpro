"""
HTML/CSS renderer -- the "max-beauty" path.

Turns a Deck into ONE self-contained .html file: fixed 1280x720 (16:9) slides,
mesh-gradient backgrounds, glassmorphism, bento grids, grain overlay, premium
type and inline SVG charts/icons. The same file prints to a pixel-perfect PDF
via headless Chrome (@page is set to 13.333in x 7.5in to match PowerPoint).
"""
from __future__ import annotations

import html as _html
import math
import re
import urllib.parse

from . import assets
from .schema import Deck, Slide
from .theme import STYLE_SPECS, Theme, hex_to_rgb, with_alpha


def _mix(a: str, b: str, t: float) -> str:
    """Blend two hex colours; used to derive a 'faint' tertiary-text tone."""
    ar, ag, ab = hex_to_rgb(a); br, bg, bb = hex_to_rgb(b)
    return "#%02X%02X%02X" % (round(ar + (br - ar) * t), round(ag + (bg - ag) * t),
                              round(ab + (bb - ab) * t))

GRAIN_SVG = (
    "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='160' "
    "height='160'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' "
    "baseFrequency='0.85' numOctaves='2' stitchTiles='stitch'/%3E%3C/filter%3E"
    "%3Crect width='100%25' height='100%25' filter='url(%23n)'/%3E%3C/svg%3E"
)


def _build_stars_svg() -> str:
    """A deterministic 1280x720 starfield (data-URI) for the 'stars' style."""
    seed = 20260601
    dots = []
    for _ in range(90):
        seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF; x = seed % 1280
        seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF; y = seed % 720
        seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF; r = 0.5 + (seed % 100) / 100 * 1.4
        seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF; o = 0.25 + (seed % 100) / 100 * 0.65
        dots.append(f"<circle cx='{x}' cy='{y}' r='{r:.1f}' fill='white' opacity='{o:.2f}'/>")
    svg = (f"<svg xmlns='http://www.w3.org/2000/svg' width='1280' height='720'>"
           f"{''.join(dots)}</svg>")
    return "data:image/svg+xml," + urllib.parse.quote(svg)


STARS_SVG = _build_stars_svg()


def esc(s) -> str:
    return _html.escape(str(s)).replace("\n", "<br>")


def _chart_colors(t: Theme):
    p = t.palette
    return dict(accent=p.primary, accent2=p.secondary, text=p.text,
                muted=p.muted, family=t.fonts.body_web, dark=p.dark)


def _palette_cycle(t: Theme):
    """A 6-colour categorical palette (theme's two accents first) for pie / segment
    fills when the data doesn't specify per-item colours."""
    p = t.palette
    return [p.primary, p.secondary, "#F5A524", "#16C784", "#FF6B6B", "#A78BFA"]


# ---------------------------------------------------------------- archetypes
def _cover(s: Slide, t: Theme) -> str:
    p = t.palette
    foot = s.get("footer", "")
    return f"""
    <div class="pad cover">
      <div class="kicker">{_kicker(s.get('kicker',''))}</div>
      <h1 class="cover-title">{esc(s.get('title',''))}</h1>
      <p class="cover-sub">{esc(s.get('subtitle',''))}</p>
      <div class="cover-foot">{esc(foot)}</div>
    </div>
    <div class="cover-orb"></div>"""


def _section(s: Slide, t: Theme) -> str:
    num = s.get("num", "")
    return f"""
    <div class="pad section">
      <div class="section-num">{esc(num)}</div>
      <h2 class="section-title">{esc(s.get('title',''))}</h2>
      <p class="section-sub">{esc(s.get('subtitle',''))}</p>
    </div>"""


def _agenda(s: Slide, t: Theme) -> str:
    items = s.get("items", [])
    rows = "".join(
        f'<div class="agenda-row"><span class="agenda-n">{i:02d}</span>'
        f'<span class="agenda-t">{esc(it)}</span></div>'
        for i, it in enumerate(items, 1))
    return f"""
    <div class="pad">
      {_head(s)}
      <div class="agenda">{rows}</div>
    </div>"""


def _kpi(s: Slide, t: Theme) -> str:
    items = s.get("items", [])
    cards = []
    for it in items:
        delta = ""
        if it.get("delta"):
            up = it.get("up", True)
            arrow = "&#9650;" if up else "&#9660;"
            cls = "up" if up else "down"
            delta = f'<span class="delta {cls}">{arrow} {esc(it["delta"])}</span>'
        cards.append(
            f'<div class="card kpi-card glass">'
            f'<div class="kpi-value grad-text">{esc(it.get("value",""))}</div>'
            f'<div class="kpi-label">{esc(it.get("label",""))}{delta}</div></div>')
    # Size the headline value to FIT: shrink as cards multiply AND as the longest
    # value grows, so e.g. "Rs 4,20,000 Cr" x5 never spills off the row. Tuned to
    # the ~1180px wide logical row; narrow formats stack full-width (own size in CSS).
    n = max(1, len(items))
    longest = max((len(str(it.get("value", ""))) for it in items), default=4)
    cardw = (1180 - (n - 1) * 24) / n - 60          # approx inner width per card
    by_len = cardw / (0.60 * max(longest, 4))        # chars-fit estimate
    by_count = 74 - max(0, n - 3) * 8                 # 3->74 4->66 5->58 6->50
    vfs = int(max(30, min(72, by_count, by_len)))
    return f"""
    <div class="pad">
      {_head(s)}
      <div class="kpi-row" style="--kvf:{vfs}px">{''.join(cards)}</div>
      {_caption(s)}
    </div>"""


def _stat(s: Slide, t: Theme) -> str:
    return f"""
    <div class="pad stat-wrap">
      <div class="kicker">{_kicker(s.get('kicker',''))}</div>
      <div class="stat-number grad-text">{esc(s.get('value',''))}</div>
      <p class="stat-context">{esc(s.get('context',''))}</p>
      {_caption(s)}
    </div>"""


def _bento(s: Slide, t: Theme) -> str:
    """Density-aware bento: tiles, fonts, padding and the body line-budget all
    scale to the tile count so 1–9 tiles fit the fixed 720px slide without the
    grid overflowing the edge. The grid is height-constrained (see CSS); tiles
    clip with an ellipsis at a computed line boundary instead of mid-sentence."""
    tile_data = s.get("tiles", [])
    # rows the 6-column grid needs (each tile spans 2 by default → 3 per row)
    total_span = sum(int(tl.get("span", 2) or 2) for tl in tile_data) or 1
    rows = max(1, -(-total_span // 6))            # ceil(total_span / 6)
    d = min(max(rows, 1), 3)                       # density tier 1 / 2 / 3
    icon_px = {1: 26, 2: 22, 3: 18}[d]
    tiles = []
    for tl in tile_data:
        span = tl.get("span", 2)
        tall = "tall" if tl.get("tall") else ""
        ic = (f'<div class="tile-ic">{assets.icon(tl["icon"], icon_px)}</div>'
              if tl.get("icon") else "")
        body = f'<p class="tile-body">{esc(tl["body"])}</p>' if tl.get("body") else ""
        tiles.append(
            f'<div class="card tile {tall}" style="grid-column:span {span}">'
            f'{ic}<h3 class="tile-title">{esc(tl.get("title",""))}</h3>{body}</div>')
    pad_cls = "pad bento-dense" if d >= 2 else "pad"
    return f"""
    <div class="{pad_cls}">
      {_head(s)}
      <div class="bento d{d}">{''.join(tiles)}</div>
    </div>"""


def _comparison(s: Slide, t: Theme) -> str:
    from .diagram_kit import harvey_level, harvey_cell_svg
    p = t.palette
    cols = s.get("columns", [])
    hl = s.get("highlight", 1)
    head = "".join(
        f'<th class="{"hl" if i==hl else ""}">{esc(c)}</th>'
        for i, c in enumerate(cols))
    body_rows = []
    for row in s.get("rows", []):
        cells = [f'<td class="row-label">{esc(row[0])}</td>']
        for i, v in enumerate(row[1:], 1):
            lvl = harvey_level(v)
            if lvl is not None:                       # 0..4 / 0.0..1.0 → Harvey ball
                inner = (f'<span class="hb">'
                         f'{harvey_cell_svg(lvl, fill="var(--primary)", empty=with_alpha(p.text,.25))}</span>')
            elif v is True:
                inner = f'<span class="yes">{assets.icon("check",20)}</span>'
            elif v is False:
                inner = f'<span class="no">{assets.icon("x",20)}</span>'
            else:
                inner = esc(v)
            cells.append(f'<td class="{"hl" if i==hl else ""}">{inner}</td>')
        body_rows.append("<tr>" + "".join(cells) + "</tr>")
    return f"""
    <div class="pad">
      {_head(s)}
      <table class="cmp"><thead><tr>{head}</tr></thead>
      <tbody>{''.join(body_rows)}</tbody></table>
    </div>"""


def _process(s: Slide, t: Theme) -> str:
    steps = s.get("steps", [])
    chips = []
    for i, st in enumerate(steps, 1):
        arrow = '<div class="proc-arrow">' + assets.icon("arrow-right", 22) + '</div>' \
            if i < len(steps) else ""
        body = f'<p class="proc-body">{esc(st.get("body",""))}</p>' if st.get("body") else ""
        chips.append(
            f'<div class="proc-step"><div class="card proc-card glass">'
            f'<div class="proc-n">{i:02d}</div>'
            f'<h3 class="proc-title">{esc(st.get("title",""))}</h3>{body}</div></div>{arrow}')
    return f"""
    <div class="pad">
      {_head(s)}
      <div class="proc">{''.join(chips)}</div>
    </div>"""


def _timeline(s: Slide, t: Theme) -> str:
    items = []
    for e in s.get("events", []):
        body = f'<p class="tl-body">{esc(e.get("body",""))}</p>' if e.get("body") else ""
        items.append(
            f'<div class="tl-item"><div class="tl-date">{esc(e.get("date",""))}</div>'
            f'<div class="tl-dot"></div>'
            f'<div class="card glass tl-card"><h3 class="tl-title">{esc(e.get("title",""))}</h3>'
            f'{body}</div></div>')
    return f"""
    <div class="pad">
      {_head(s)}
      <div class="tl">{''.join(items)}</div>
    </div>"""


def _funnel(s: Slide, t: Theme) -> str:
    stages = s.get("stages", [])
    n = len(stages) or 1
    bands = []
    for i, st in enumerate(stages):
        w = 100 - i * (54 / (n - 1)) if n > 1 else 100        # 100% → 46%
        b = 1.16 - i * (0.36 / (n - 1)) if n > 1 else 1.0      # top brightest
        cap = f'<span class="fn-cap">{esc(st.get("caption",""))}</span>' if st.get("caption") else ""
        val = st.get("value", "")
        valh = f'<span class="fn-val">{esc(str(val))}</span>' if val not in (None, "") else ""
        bands.append(
            f'<div class="fn-band" style="width:{w:.1f}%;filter:brightness({b:.2f})">'
            f'<span class="fn-label">{esc(st.get("label",""))}{cap}</span>{valh}</div>')
    return f"""
    <div class="pad">
      {_head(s)}
      <div class="funnel">{''.join(bands)}</div>
    </div>"""


def _pyramid(s: Slide, t: Theme) -> str:
    layers = s.get("layers", [])
    n = len(layers) or 1
    rows = []
    for i, ly in enumerate(layers):
        w = 40 + i * (56 / (n - 1)) if n > 1 else 80          # apex 40% → base 96%
        b = 1.18 - i * (0.4 / (n - 1)) if n > 1 else 1.0       # apex brightest
        body = f'<span class="py-body">{esc(ly.get("body",""))}</span>' if ly.get("body") else ""
        rows.append(
            f'<div class="py-row" style="width:{w:.1f}%;filter:brightness({b:.2f})">'
            f'<span class="py-title">{esc(ly.get("title",""))}</span>{body}</div>')
    return f"""
    <div class="pad">
      {_head(s)}
      <div class="pyramid">{''.join(rows)}</div>
    </div>"""


def _cycle(s: Slide, t: Theme) -> str:
    steps = s.get("steps", [])
    n = len(steps) or 1
    p = t.palette
    cc = _palette_cycle(t)
    fam, famh = t.fonts.body_web, t.fonts.heading_web
    cx, cy, rx, ry, nr = 500, 230, 352, 168, 46
    out = [f'<svg viewBox="0 0 1000 480" width="100%" height="100%" '
           f'preserveAspectRatio="xMidYMid meet" font-family="{fam}">',
           f'<defs><marker id="cyc-ah" markerWidth="9" markerHeight="9" refX="6.5" refY="3" '
           f'orient="auto"><path d="M0,0 L7,3 L0,6 Z" fill="{p.muted}"/></marker></defs>']
    pos = []
    for i in range(n):
        ang = math.radians(-90 + i * 360 / n)
        pos.append((cx + rx * math.cos(ang), cy + ry * math.sin(ang)))
    for i in range(n):                                          # curved arrows along the loop
        x0, y0 = pos[i]; x1, y1 = pos[(i + 1) % n]
        dx, dy = x1 - x0, y1 - y0; d = math.hypot(dx, dy) or 1
        ux, uy = dx / d, dy / d
        sx, sy = x0 + ux * (nr + 8), y0 + uy * (nr + 8)
        ex, ey = x1 - ux * (nr + 17), y1 - uy * (nr + 17)
        mx, my = (sx + ex) / 2, (sy + ey) / 2
        ox, oy = mx - cx, my - cy; od = math.hypot(ox, oy) or 1
        qx, qy = mx + ox / od * 34, my + oy / od * 34
        out.append(f'<path d="M{sx:.1f},{sy:.1f} Q{qx:.1f},{qy:.1f} {ex:.1f},{ey:.1f}" '
                   f'fill="none" stroke="{p.muted}" stroke-opacity="0.55" stroke-width="2.5" '
                   f'marker-end="url(#cyc-ah)"/>')
    for i, (x, y) in enumerate(pos):                            # nodes
        col = cc[i % len(cc)]
        st = steps[i]
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{nr}" fill="{col}" fill-opacity="0.16" '
                   f'stroke="{col}" stroke-width="2.5"/>')
        out.append(_text_svg(x, y + 1, str(i + 1), 30, col, 800, famh))
        out.append(_text_svg(x, y + nr + 23, _clip(st.get("title", ""), 22), 16, p.text, 700, fam))
        if st.get("body"):
            out.append(_text_svg(x, y + nr + 42, _clip(st.get("body", ""), 30), 12.5, p.muted, 500, fam))
    out.append("</svg>")
    return f"""
    <div class="pad">
      {_head(s)}
      <div class="cycle-wrap">{''.join(out)}</div>
    </div>"""


def _diagram(s: Slide, t: Theme) -> str:
    """Conceptual graphics (roads, chains, concentric rings, venns, orbits,
    gears, pyramids, quadrants, …). Dispatches by the `diagram` kind to the
    SVG builders in diagrams_html — Gamma's whole visual vocabulary."""
    from . import diagrams_html
    inner = diagrams_html.render(s.get("diagram", ""), s.content, t)
    return f"""
    <div class="pad">
      {_head(s)}
      <div class="diagram-wrap">{inner}</div>
      {_caption(s)}
    </div>"""


def _split(s: Slide, t: Theme) -> str:
    body = s.get("body", [])
    if isinstance(body, str):
        body_html = f'<p class="lead">{esc(body)}</p>'
    else:
        body_html = '<ul class="ticks">' + "".join(
            f'<li>{assets.icon("check",18)}<span>{esc(b)}</span></li>' for b in body) + "</ul>"
    return f"""
    <div class="pad split">
      <div class="split-l">
        <div class="kicker">{_kicker(s.get('kicker',''))}</div>
        <h2 class="title">{esc(s.get('title',''))}</h2>
        {body_html}
      </div>
      <div class="split-r">{_visual(s.get('visual',{}), t)}</div>
    </div>"""


def _visual(v: dict, t: Theme) -> str:
    kind = v.get("kind")
    if kind == "stack":
        boxes = []
        for b in v.get("items", []):
            tag = f'<span class="stack-tag">{esc(b["tag"])}</span>' if b.get("tag") else ""
            ic = assets.icon(b.get("icon", "layers"), 22)
            boxes.append(
                f'<div class="card stack-box glass"><div class="stack-ic">{ic}</div>'
                f'<div><div class="stack-title">{esc(b.get("title",""))}</div>'
                f'<div class="stack-sub">{esc(b.get("sub",""))}</div></div>{tag}</div>')
        join = '<div class="stack-join"></div>'
        return f'<div class="stack">{join.join(boxes)}</div>'
    if kind == "chart":
        return _chart_svg(v, t)
    return ""


def _chart(s: Slide, t: Theme) -> str:
    return f"""
    <div class="pad">
      {_head(s)}
      <div class="chart-box card glass">{_chart_svg(s.content, t)}</div>
      {_caption(s)}
    </div>"""


def _chart_svg(c: dict, t: Theme) -> str:
    """Resilient: malformed chart data renders a placeholder, never crashes the
    whole deck render."""
    try:
        return _chart_svg_build(c, t)
    except (KeyError, IndexError, TypeError, ValueError):
        return ('<div style="color:var(--muted);font-size:14px;text-align:center;'
                'padding:40px">chart data unavailable</div>')


def _chart_svg_build(c: dict, t: Theme) -> str:
    cc = _chart_colors(t)
    kind = c.get("chart", "bar")
    if kind == "bar":
        return assets.bar_chart(c["cats"], c["values"], accent=cc["accent"],
                                text=cc["text"], muted=cc["muted"], family=cc["family"],
                                value_fmt=c.get("fmt", "{:.0f}"))
    if kind == "line":
        return assets.line_chart(c["labels"], c["values"], accent=cc["accent2"],
                                 text=cc["text"], muted=cc["muted"], family=cc["family"])
    if kind == "area":
        return assets.area_chart(c["labels"], c["values"], accent=cc["accent2"],
                                 text=cc["text"], muted=cc["muted"], family=cc["family"],
                                 value_fmt=c.get("fmt", "{:.0f}"))
    if kind == "donut":
        segs = [(s_["label"], s_["value"], s_["color"]) for s_ in c["segments"]]
        return assets.donut_chart(segs, text=cc["text"], family=cc["family"],
                                  center_label=c.get("center", ""),
                                  center_sub=c.get("center_sub", ""))
    if kind == "pie":
        segs = [(s_.get("label", ""), s_["value"],
                 s_.get("color") or _palette_cycle(t)[i % 6])
                for i, s_ in enumerate(c["segments"])]
        return assets.pie_chart(segs, text=cc["text"], muted=cc["muted"], family=cc["family"])
    if kind == "radar":
        series = [(s_["name"], s_["values"], s_["color"]) for s_ in c["series"]]
        legend = "".join(
            f'<span class="leg"><i style="background:{s_["color"]}"></i>{esc(s_["name"])}</span>'
            for s_ in c["series"])
        svg = assets.radar_chart(c["axes"], series, family=cc["family"],
                                 text=cc["text"], muted=cc["muted"],
                                 vmax=c.get("vmax", 10))
        return f'<div class="radar-wrap">{svg}<div class="legend">{legend}</div></div>'
    # ---- extended chart family (adapt the object content shape → generator args) ----
    fmt = c.get("fmt", "{:.0f}")
    pal = _palette_cycle(t)
    if kind == "scatter":
        pts = [(p["x"], p["y"]) for p in c["points"]]
        return assets.scatter_chart([("", pts, cc["accent"])], accent=cc["accent"], text=cc["text"],
                                    muted=cc["muted"], family=cc["family"],
                                    x_label=c.get("xlabel", ""), y_label=c.get("ylabel", ""))
    if kind == "bubble":
        pts = [(p["x"], p["y"], p.get("r", 1)) for p in c["points"]]
        return assets.bubble_chart([("", pts, cc["accent"])], accent=cc["accent"], text=cc["text"],
                                   muted=cc["muted"], family=cc["family"],
                                   x_label=c.get("xlabel", ""), y_label=c.get("ylabel", ""))
    if kind in ("stacked", "stacked100"):
        series = [(s.get("name", ""), s.get("values", []), s.get("color")) for s in c["series"]]
        return assets.stacked_bar_chart(c["cats"], series, text=cc["text"], muted=cc["muted"],
                                        family=cc["family"], normalize=(kind == "stacked100"),
                                        value_fmt=fmt, palette=pal)
    if kind == "slope":
        items = [(s.get("name", ""), s.get("start", 0), s.get("end", 0), s.get("color")) for s in c["series"]]
        return assets.slope_chart(items, accent=cc["accent"], text=cc["text"], muted=cc["muted"],
                                  family=cc["family"], start_label=c.get("left", ""),
                                  end_label=c.get("right", ""), value_fmt=fmt, palette=pal)
    if kind == "combo":
        b, ln = c["bars"], c["line"]
        return assets.combo_chart(c["cats"], (b.get("name", ""), b.get("values", []), b.get("color")),
                                  (ln.get("name", ""), ln.get("values", []), ln.get("color")),
                                  accent=cc["accent"], accent2=cc["accent2"], text=cc["text"],
                                  muted=cc["muted"], family=cc["family"], value_fmt=fmt,
                                  line_fmt=c.get("line_fmt", "{:.1f}"))
    if kind == "waterfall":
        steps = [(s.get("label", ""), s.get("value", 0), s.get("type", "delta")) for s in c["steps"]]
        return assets.waterfall_chart(steps, accent=cc["accent"], text=cc["text"], muted=cc["muted"],
                                      family=cc["family"], value_fmt=fmt)
    if kind == "tornado":
        L, R = c["left"], c["right"]
        return assets.tornado_chart(c["cats"], (L.get("name", ""), L.get("values", []), L.get("color")),
                                    (R.get("name", ""), R.get("values", []), R.get("color")),
                                    accent=cc["accent"], accent2=cc["accent2"], text=cc["text"],
                                    muted=cc["muted"], family=cc["family"], value_fmt=fmt)
    if kind == "candlestick":
        ohlc = [(o["o"], o["h"], o["l"], o["c"]) for o in c["ohlc"]]
        return assets.candlestick_chart(c["cats"], ohlc, accent=cc["accent"], text=cc["text"],
                                        muted=cc["muted"], family=cc["family"],
                                        value_fmt=c.get("fmt", "{:.2f}"))
    if kind == "heatmap":
        return assets.heatmap_chart(c["xlabels"], c["ylabels"], c["matrix"], accent=cc["accent"],
                                    text=cc["text"], muted=cc["muted"], family=cc["family"],
                                    value_fmt=fmt, dark=cc["dark"])
    if kind == "dumbbell":
        items = [(it.get("label", ""), it.get("a", 0), it.get("b", 0)) for it in c["items"]]
        return assets.dumbbell_chart(items, a_color=cc["accent2"], b_color=cc["accent"], text=cc["text"],
                                     muted=cc["muted"], family=cc["family"], a_label=c.get("a_label", ""),
                                     b_label=c.get("b_label", ""), value_fmt=fmt)
    if kind == "lollipop":
        return assets.lollipop_chart(c["cats"], c["values"], accent=cc["accent"], text=cc["text"],
                                     muted=cc["muted"], family=cc["family"], value_fmt=fmt, palette=pal)
    if kind == "marimekko":
        series = [(s.get("name", ""), s.get("values", []), s.get("color")) for s in c["series"]]
        return assets.marimekko_chart(c["cats"], c["weights"], series, accent=cc["accent"],
                                      text=cc["text"], muted=cc["muted"], family=cc["family"], palette=pal)
    return ""


def _pricing(s: Slide, t: Theme) -> str:
    plans = s.get("plans", [])
    n = max(1, len(plans))
    pvf = max(30, 48 - max(0, n - 3) * 5)            # shrink price as columns multiply
    cards = []
    for pl in plans:
        feats = "".join(
            f'<li>{assets.icon("check",17)}<span>{esc(f)}</span></li>'
            for f in pl.get("features", []))
        feat = "featured" if pl.get("featured") else ""
        badge = '<div class="badge">Most popular</div>' if pl.get("featured") else ""
        cards.append(
            f'<div class="card price-card {feat}">{badge}'
            f'<div class="price-name">{esc(pl.get("name",""))}</div>'
            f'<div class="price-amt"><span class="grad-text">{esc(pl.get("price",""))}</span>'
            f'<span class="price-per">{esc(pl.get("period",""))}</span></div>'
            f'<ul class="ticks">{feats}</ul>'
            f'<div class="price-cta">{esc(pl.get("cta",""))}</div></div>')
    return f"""
    <div class="pad">
      {_head(s)}
      <div class="pricing" style="--pvf:{pvf}px">{''.join(cards)}</div>
    </div>"""


def _quote(s: Slide, t: Theme) -> str:
    return f"""
    <div class="pad quote-wrap">
      <div class="quote-mark grad-text">&ldquo;</div>
      <blockquote class="quote">{esc(s.get('quote',''))}</blockquote>
      <div class="quote-by">{esc(s.get('attribution',''))}</div>
    </div>"""


def _cta(s: Slide, t: Theme) -> str:
    btn = s.get("button", "")
    btn_html = f'<div class="cta-btn">{esc(btn)} {assets.icon("arrow-right",20)}</div>' if btn else ""
    return f"""
    <div class="pad cta">
      <div class="kicker center">{_kicker(s.get('kicker',''))}</div>
      <h1 class="cta-title">{esc(s.get('title',''))}</h1>
      <p class="cta-sub">{esc(s.get('subtitle',''))}</p>
      {btn_html}
    </div>
    <div class="cover-orb"></div>"""


def _dashboard(s: Slide, t: Theme) -> str:
    tiles = s.get("tiles", [])
    n = len(tiles) or 1
    cols = n if n <= 2 else (2 if n == 4 else 3)
    d = 1 if cols <= 2 and n <= 2 else (2 if n <= 4 else 3)
    cc = _chart_colors(t)
    out = []
    for it in tiles:
        delta = ""
        if it.get("delta"):
            up = it.get("up", True)
            arrow = "&#9650;" if up else "&#9660;"
            delta = f'<span class="delta {"up" if up else "down"}">{arrow} {esc(it["delta"])}</span>'
        spark = (f'<div class="dt-spark">{assets.sparkline(it["spark"], kind=it.get("kind","line"), accent=cc["accent"])}</div>'
                 if it.get("spark") else "")
        target = f'<div class="dt-target">Target: {esc(it["target"])}</div>' if it.get("target") else ""
        out.append(
            f'<div class="card glass dash-tile">'
            f'<div class="dt-label">{esc(it.get("label",""))}</div>'
            f'<div class="dt-main"><span class="dt-value grad-text">{esc(it.get("value",""))}</span>{delta}</div>'
            f'{spark}{target}</div>')
    return f"""
    <div class="pad">
      {_head(s)}
      <div class="dash d{d}" style="--dc:{cols}">{''.join(out)}</div>
      {_caption(s)}
    </div>"""


def _table(s: Slide, t: Theme) -> str:
    raw_cols = s.get("columns", [])
    cols = [(c if isinstance(c, dict) else {"label": c, "align": "left"}) for c in raw_cols]
    rows = s.get("rows", [])
    emph = {(e.get("r"), e.get("c")): e.get("style") for e in s.get("emphasis", []) if isinstance(e, dict)}
    _ESTYLE = {"strong": "font-weight:700;color:var(--text)", "good": "color:#16C784;font-weight:700",
               "bad": "color:#FF6B6B;font-weight:700", "accent": "color:var(--primary);font-weight:700"}
    head = "".join(f'<th class="a-{c.get("align","left")}">{esc(c.get("label",""))}</th>' for c in cols)
    body = []
    for r, row in enumerate(rows):
        tds = []
        for c in range(len(cols)):
            val = row[c] if c < len(row) else ""
            al = cols[c].get("align", "left")
            st = _ESTYLE.get(emph.get((r, c), ""), "")
            tds.append(f'<td class="a-{al}" style="{st}">{esc(val)}</td>')
        body.append("<tr>" + "".join(tds) + "</tr>")
    dense = "dense" if (len(rows) > 8 or len(cols) > 5) else ""
    ts = 18 if not dense else (15 if len(rows) <= 12 else 13)
    return f"""
    <div class="pad">
      {_head(s)}
      <div class="tbl-wrap"><table class="dtbl {dense}" style="font-size:{ts}px">
      <thead><tr>{head}</tr></thead><tbody>{''.join(body)}</tbody></table></div>
      {_caption(s)}
    </div>"""


def _gantt_ord(v):
    import datetime as _dt
    s = str(v).strip()
    for fmt in ("%Y-%m-%d", "%Y-%m", "%Y/%m/%d", "%Y"):
        try:
            return _dt.datetime.strptime(s, fmt).date().toordinal()
        except ValueError:
            continue
    return None


def _gantt(s: Slide, t: Theme) -> str:
    import datetime as _dt
    tasks = s.get("tasks", [])[:9]
    n = len(tasks) or 1
    scale = s.get("scale", {}) or {}
    p = t.palette
    starts = [_gantt_ord(tk.get("start")) for tk in tasks]
    ends = [_gantt_ord(tk.get("end")) for tk in tasks]
    good = [v for v in starts + ends + [_gantt_ord(scale.get("start")), _gantt_ord(scale.get("end"))] if v]
    use_dates = len(good) >= 2
    s0 = _gantt_ord(scale.get("start")) or (min(good) if good else 0)
    s1 = _gantt_ord(scale.get("end")) or (max(good) if good else 1)
    span = max(1, s1 - s0)
    LEFT, RIGHT, TOP = 210, 980, 58
    plotw = RIGHT - LEFT
    rowh = min(48, (440 - TOP) / n)
    fam, famh = t.fonts.body_web, t.fonts.heading_web

    def X(o):
        return LEFT + max(0, min(1, (o - s0) / span)) * plotw
    out = ['<svg viewBox="0 0 1000 480" width="100%" height="100%" preserveAspectRatio="xMidYMid meet" '
           f'font-family="{fam}">',
           f'<defs><linearGradient id="gbar" x1="0" y1="0" x2="1" y2="0">'
           f'<stop offset="0" stop-color="{p.primary}"/><stop offset="1" stop-color="{p.secondary}"/>'
           f'</linearGradient></defs>']
    # time-axis gridlines + labels
    if use_dates:
        d0 = _dt.date.fromordinal(s0)
        ticks = []
        y, m = d0.year, d0.month
        while True:
            o = _dt.date(y, m, 1).toordinal()
            if o > s1:
                break
            if o >= s0:
                ticks.append((o, _dt.date(y, m, 1).strftime("%b")))
            m += 1
            if m > 12:
                m = 1; y += 1
        for o, lab in ticks[:10]:
            gx = X(o)
            out.append(f'<line x1="{gx:.1f}" y1="{TOP}" x2="{gx:.1f}" y2="440" stroke="{p.muted}" stroke-opacity="0.15"/>')
            out.append(_text_svg(gx, TOP - 10, lab, 12, p.muted, 500, fam))
    for i, tk in enumerate(tasks):
        ry = TOP + i * rowh
        cy = ry + rowh / 2
        out.append(_text_svg2(LEFT - 12, cy + 4, _clip(tk.get("label", ""), 24), 13, p.text, 700, famh, "end"))
        o_s = starts[i] if use_dates and starts[i] else (s0 + span * i / max(n, 1))
        o_e = ends[i] if use_dates and ends[i] else (o_s + span / max(n, 1))
        if tk.get("milestone") or o_e <= o_s:
            mx = X(o_s)
            out.append(f'<path d="M{mx:.1f},{cy-9:.1f} L{mx+9:.1f},{cy:.1f} L{mx:.1f},{cy+9:.1f} L{mx-9:.1f},{cy:.1f} Z" fill="{p.secondary}"/>')
        else:
            x0, x1 = X(o_s), X(o_e)
            col = tk.get("color")
            fillv = f'fill="{col}"' if isinstance(col, str) and _HEX.match(col) else 'fill="url(#gbar)"'
            out.append(f'<rect x="{x0:.1f}" y="{ry+8:.1f}" width="{max(8,x1-x0):.1f}" height="{rowh-18:.1f}" rx="7" {fillv}/>')
    out.append("</svg>")
    return f"""
    <div class="pad">
      {_head(s)}
      <div class="diagram-wrap gantt-wrap">{''.join(out)}</div>
      {_caption(s)}
    </div>"""


# ---------------------------------------------------------------- shared bits
def _text_svg2(x, y, s, size, fill, weight, family, anchor) -> str:
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" '
            f'text-anchor="{anchor}" font-weight="{weight}" font-family="{family}">{esc(s)}</text>')


def _text_svg(x, y, s, size, fill, weight, family) -> str:
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" '
            f'text-anchor="middle" font-weight="{weight}" font-family="{family}">{esc(s)}</text>')


def _clip(s: str, n: int) -> str:
    s = s or ""
    return s if len(s) <= n else s[:n - 1].rstrip() + "…"


def _kicker(text: str) -> str:
    if not text:
        return ""
    return f'<span class="kdot"></span>{esc(text)}'


def _head(s: Slide) -> str:
    k = s.get("kicker", "")
    sub = s.get("subtitle", "")
    return (
        f'<div class="kicker">{_kicker(k)}</div>'
        f'<h2 class="title">{esc(s.get("title",""))}</h2>'
        + (f'<p class="head-sub">{esc(sub)}</p>' if sub else ""))


def _caption(s: Slide) -> str:
    c = s.get("caption", "")
    return f'<div class="caption">{esc(c)}</div>' if c else ""


_BUILDERS = {
    "cover": _cover, "section": _section, "agenda": _agenda, "kpi": _kpi,
    "stat": _stat, "bento": _bento, "comparison": _comparison, "process": _process,
    "timeline": _timeline, "funnel": _funnel, "pyramid": _pyramid, "cycle": _cycle,
    "diagram": _diagram, "dashboard": _dashboard, "table": _table, "gantt": _gantt,
    "split": _split, "chart": _chart, "pricing": _pricing, "quote": _quote, "cta": _cta,
}


def _slide_bg(s: Slide, t: Theme) -> str:
    """Per-archetype background flavour. Vivid themes get the rich feature
    gradient on every slide; restrained themes keep content slides clean."""
    a = s.archetype
    if a in ("cover", "cta", "section"):
        return "bg-feature"
    return "bg-feature" if getattr(t, "vibrancy", 1.0) >= 1.4 else "bg-plain"


_HEX = re.compile(r"^#[0-9A-Fa-f]{3}([0-9A-Fa-f]{3})?$")


def _design_overrides(s: Slide, t: Theme) -> tuple[str, str]:
    """Per-slide visual override → (inline-style on .slide, bg-effect HTML).

    Colours map to CSS custom properties (so they cascade to just this slide);
    `bg` adds a decorative effect layer. Values are validated so the AI can't
    inject arbitrary CSS."""
    d = getattr(s, "design", None) or {}
    if not isinstance(d, dict) or not d:
        return "", ""
    p = t.palette
    cmap = {"accent": "--primary", "accent2": "--secondary", "heading_color": "--head",
            "text_color": "--text", "bg_color": "--bg", "surface_color": "--surface"}
    parts = []
    for k, var in cmap.items():
        v = d.get(k)
        if isinstance(v, str) and _HEX.match(v.strip()):
            parts.append(f"{var}:{v.strip()}")
    style = f' style="{";".join(parts)}"' if parts else ""
    fx = ""
    bg = d.get("bg")
    acc = d["accent"].strip() if isinstance(d.get("accent"), str) and _HEX.match(str(d.get("accent")).strip()) else p.primary
    acc2 = d["accent2"].strip() if isinstance(d.get("accent2"), str) and _HEX.match(str(d.get("accent2")).strip()) else p.secondary
    dark = p.dark
    if bg == "circular":
        fx = (f'radial-gradient(52% 70% at 80% 12%, {with_alpha(acc, .55 if dark else .42)} 0%, transparent 60%),'
              f'radial-gradient(45% 60% at 8% 100%, {with_alpha(acc2, .42 if dark else .30)} 0%, transparent 60%)')
    elif bg == "gradient":
        fx = (f'linear-gradient(135deg, {with_alpha(acc, .62 if dark else .42)} 0%, transparent 55%),'
              f'radial-gradient(75% 95% at 100% 110%, {with_alpha(acc2, .5 if dark else .34)} 0%, transparent 60%)')
    elif bg == "grid":
        gl = with_alpha(p.text, .06 if dark else .09)
        fx = (f'linear-gradient({gl} 1px,transparent 1px) 0 0/46px 46px,'
              f'linear-gradient(90deg,{gl} 1px,transparent 1px) 0 0/46px 46px')
    elif bg == "stars":
        fx = f'url("{STARS_SVG}")'
    fxhtml = (f'<div class="dfx" style="background:{fx};background-size:cover"></div>'
              if fx else "")
    return style, fxhtml


def _safe_src(src) -> str:
    """Allow only image-bearing URL forms; block javascript:/other schemes."""
    s = str(src or "").strip()
    if not s:
        return ""
    low = s.lower()
    if low.startswith(("data:image/", "http://", "https://", "/api/assets/", "asset:")) \
            or s.startswith(("/", "./", "../")):
        return s.replace('"', "%22").replace("\n", "")
    return ""


def _bg_image_html(s: Slide) -> str:
    src = _safe_src(getattr(s, "bg_image", ""))
    if not src:
        return ""
    scrim = max(0.0, min(1.0, float(getattr(s, "bg_scrim", 0) or 0)))
    out = f'<div class="bgimg" style="background-image:url(&quot;{src}&quot;)"></div>'
    if scrim > 0:
        out += f'<div class="bgscrim" style="opacity:{scrim:.2f}"></div>'
    return out


def _media_html(s: Slide) -> str:
    items = getattr(s, "media", None) or []
    if not items:
        return ""
    imgs = []
    for m in items:
        if not isinstance(m, dict):
            continue
        src = _safe_src(m.get("src"))
        if not src:
            continue
        x = max(0.0, min(1.0, float(m.get("x", 0.1)))) * 100
        y = max(0.0, min(1.0, float(m.get("y", 0.1)))) * 100
        w = max(0.02, min(1.0, float(m.get("w", 0.3)))) * 100
        h = max(0.02, min(1.0, float(m.get("h", 0.3)))) * 100
        fit = "contain" if m.get("fit") == "contain" else "cover"
        radius = max(0, int(m.get("radius", 12) or 0))
        shadow = "box-shadow:0 18px 50px rgba(0,0,0,.35);" if m.get("shadow", True) else ""
        imgs.append(
            f'<img class="media-img" src="{src}" alt="{esc(m.get("alt",""))}" '
            f'style="left:{x:.2f}%;top:{y:.2f}%;width:{w:.2f}%;height:{h:.2f}%;'
            f'object-fit:{fit};border-radius:{radius}px;{shadow}">')
    return f'<div class="media-layer">{"".join(imgs)}</div>' if imgs else ""


def _slot_html(s, theme: Theme, idx: int, total: int, narrow: str) -> str:
    """One slide's complete .slot markup (shared by the full render and the
    incremental single-slot re-render the editor uses for fast previews)."""
    builder = _BUILDERS.get(s.archetype)
    inner = builder(s, theme) if builder else f'<div class="pad"><h2 class="title">{esc(s.archetype)}</h2></div>'
    dstyle, dfx = _design_overrides(s, theme)
    # the content (.pad) lives in a logical box scaled to the target canvas
    # (Magic Resize); decorative + media layers fill the native canvas.
    return (
        f'<div class="slot"><div class="slide {_slide_bg(s, theme)}{narrow}"{dstyle}>'
        f'{_bg_image_html(s)}<div class="grain"></div>{dfx}'
        f'<div class="scaler">{inner}</div>{_media_html(s)}'
        f'<div class="pagenum">{idx:02d} / {total:02d}</div>'
        f'</div></div>')


def _narrow_class(deck: Deck) -> str:
    from . import formats
    fmt = getattr(deck, "format", "wide") or "wide"
    W, H = formats.dims(fmt)
    # square/story have a narrow logical width → stack the horizontal layouts
    return " narrow" if (W / H) <= 1.1 else ""


def render_slot(deck: Deck, theme: Theme, idx: int) -> str:
    """Render JUST slide `idx`'s .slot fragment — same markup as the full render,
    so the editor can splice it into the live preview without a full reload."""
    s = deck.slides[idx]
    return _slot_html(s, theme, idx + 1, len(deck.slides), _narrow_class(deck))


def render_html(deck: Deck, theme: Theme) -> str:
    from . import formats
    fmt = getattr(deck, "format", "wide") or "wide"
    W, H = formats.dims(fmt)
    narrow = _narrow_class(deck)
    slides_html = [_slot_html(s, theme, idx, len(deck.slides), narrow)
                   for idx, s in enumerate(deck.slides, 1)]
    return _DOC.format(
        title=esc(deck.title),
        fonts=_font_link(theme),
        css=_css(theme, fmt),
        body="\n".join(slides_html),
        js=_js(W, H),
    )


def _font_link(t: Theme) -> str:
    fams = []
    for f in t.fonts.google_families():
        fam = f.replace(" ", "+")
        fams.append(f"family={fam}:wght@300;400;500;600;700;800;900")
    q = "&".join(fams)
    return (f'<link rel="preconnect" href="https://fonts.googleapis.com">'
            f'<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
            f'<link href="https://fonts.googleapis.com/css2?{q}&display=swap" rel="stylesheet">')


def _css(t: Theme, fmt: str = "wide") -> str:
    from . import formats
    W, H = formats.dims(fmt)
    # the design is authored for a 1280x720-ish logical box; lay content out in a
    # logical box of the target ASPECT, then scale it to fill the real canvas, so
    # type/spacing grow with the canvas and the layout reflows to the new shape.
    k = round(min(H / 720.0, W / 700.0), 4)
    LW, LH = round(W / k, 1), round(H / k, 1)
    portrait = H > W
    pg_w, pg_h = round(W / 96.0, 3), round(H / 96.0, 3)   # PDF @page size (96px = 1in)
    p = t.palette
    sc = t.scale
    dark = p.dark
    vib = max(0.2, getattr(t, "vibrancy", 1.0))
    glow = max(0.2, getattr(t, "glow", 1.0))
    # mesh blobs: brighter on dark themes; vibrancy pushes them far higher
    o1 = round(min(0.92, (0.55 if dark else 0.18) * vib), 3)
    o2 = round(min(0.85, (0.45 if dark else 0.14) * vib), 3)
    blob1 = with_alpha(p.primary, o1)
    blob2 = with_alpha(p.secondary, o2)
    orb_op = round(min(0.95, (0.6 if dark else 0.30) * glow), 3)
    grain_op = 0.06 if dark else 0.045
    card_sh = "0 1px 2px rgba(0,0,0,.18), 0 18px 50px rgba(0,0,0,.40)" if dark \
        else "0 1px 2px rgba(16,24,40,.05), 0 16px 40px rgba(16,24,40,.10)"
    if dark and glow > 1.3:   # neon/bold bloom: a soft accent halo on cards
        card_sh += f", 0 0 46px {with_alpha(p.primary, round(min(0.22, 0.10 * glow), 3))}"
    glass_bg = with_alpha("#FFFFFF", 0.06) if dark else with_alpha("#FFFFFF", 0.65)
    glass_bd = with_alpha("#FFFFFF", 0.12) if dark else with_alpha(p.text, 0.06)
    return f""":root{{
  --bg:{p.bg}; --surface:{p.surface}; --surface2:{p.surface2};
  --text:{p.text}; --head:var(--text); --muted:{p.muted}; --faint:{_mix(p.muted, p.bg, 0.42)}; --primary:{p.primary}; --secondary:{p.secondary};
  --border:{p.border}; --blob1:{blob1}; --blob2:{blob2};
  --fh:'{t.fonts.heading_web}','Segoe UI',system-ui,sans-serif;
  --fb:'{t.fonts.body_web}','Segoe UI',system-ui,sans-serif;
  --card-sh:{card_sh}; --glass-bg:{glass_bg}; --glass-bd:{glass_bd};
  --s:1;
}}
*{{box-sizing:border-box;margin:0;padding:0}}
html,body{{background:{('#06060A' if dark else '#E7EAF0')};
  font-family:var(--fb);-webkit-font-smoothing:antialiased;color:var(--text)}}
.deck{{display:flex;flex-direction:column;align-items:center;gap:34px;padding:46px 0 80px}}
.slot{{}}
.slide{{position:relative;width:{W}px;height:{H}px;overflow:hidden;background:var(--bg);
  color:var(--text);border-radius:22px;box-shadow:0 30px 90px rgba(0,0,0,.5);
  zoom:var(--s);isolation:isolate}}
/* Magic Resize: content laid out in a logical box, scaled to fill the canvas */
.scaler{{position:absolute;top:0;left:0;width:{LW}px;height:{LH}px;
  transform:scale({k});transform-origin:top left;z-index:2}}
.cover-title,.section-title,.title,.cta-title{{color:var(--head)}}
/* designed typography: balanced headline ragging + pretty body (progressive, safe) */
.cover-title,.section-title,.title,.cta-title,.quote,.stat-context,.head-sub{{text-wrap:balance}}
.cover-sub,.lead,.tile-body,.proc-body,.section-sub{{text-wrap:pretty}}
.dfx{{position:absolute;inset:0;z-index:1;pointer-events:none}}
.bgimg{{position:absolute;inset:0;z-index:0;background-size:cover;background-position:center;background-repeat:no-repeat}}
.bgscrim{{position:absolute;inset:0;z-index:0;background:#000;pointer-events:none}}
.media-layer{{position:absolute;inset:0;z-index:5;pointer-events:none}}
.media-img{{position:absolute;display:block;object-position:center;background:var(--surface)}}
.bg-plain::before,.bg-feature::before{{content:'';position:absolute;inset:0;z-index:0;
  background:
    radial-gradient(60% 70% at 8% 4%, var(--blob1) 0%, transparent 55%),
    radial-gradient(55% 65% at 100% 100%, var(--blob2) 0%, transparent 55%);}}
.bg-feature::before{{background:
    radial-gradient(70% 90% at 12% 0%, var(--blob1) 0%, transparent 60%),
    radial-gradient(80% 90% at 100% 110%, var(--blob2) 0%, transparent 60%),
    radial-gradient(40% 50% at 85% 10%, var(--blob2) 0%, transparent 60%);}}
.grain{{position:absolute;inset:0;z-index:1;pointer-events:none;opacity:{grain_op};
  background-image:url("{GRAIN_SVG}");background-size:170px;mix-blend-mode:overlay}}
.scaler>.cover-orb{{z-index:2}}
.pad{{position:relative;height:100%;width:100%;padding:72px 84px;display:flex;flex-direction:column;
  z-index:2;overflow:hidden}}
.pagenum{{position:absolute;right:34px;bottom:26px;font-size:12px;letter-spacing:.12em;
  color:var(--muted);opacity:.7;z-index:3;font-variant-numeric:tabular-nums}}
/* narrow canvases (square / story): stack the horizontal layouts so they breathe */
.narrow .split{{flex-direction:column;gap:30px;align-items:stretch}}
.narrow .split-l,.narrow .split-r{{flex:none;width:100%;min-width:0}}
.narrow .kpi-row{{flex-direction:column;gap:18px}}
.narrow .kpi-value{{font-size:60px}}   /* stacked = full width, so keep it bold */
.narrow .proc{{flex-direction:column;gap:14px}}
.narrow .proc-step{{flex-direction:row}}
.narrow .proc-arrow{{transform:rotate(90deg)}}
.narrow .pricing{{flex-direction:column}}
.narrow .bento{{grid-template-columns:repeat(2,1fr)}}
.narrow .tl{{grid-auto-flow:row;grid-auto-columns:1fr;gap:14px}}
.narrow .tl::before{{display:none}}
.narrow .tl-item{{grid-template-rows:none;grid-template-columns:60px 16px 1fr;align-items:center}}

/* typography */
.kicker{{display:inline-flex;align-items:center;gap:9px;text-transform:uppercase;
  letter-spacing:.22em;font-size:{sc.kicker}px;font-weight:600;color:var(--primary);margin-bottom:18px}}
.kicker.center{{justify-content:center}}
.kdot{{width:22px;height:2px;border-radius:2px;background:var(--primary);display:inline-block}}
.title{{font-family:var(--fh);font-size:{sc.title}px;line-height:{t.lh.title};font-weight:700;
  letter-spacing:-.02em;max-width:80%}}
.head-sub{{color:var(--muted);font-size:{sc.subtitle}px;margin-top:12px;max-width:64%;line-height:1.4}}
.grad-text{{background:linear-gradient(105deg,var(--primary),var(--secondary));
  -webkit-background-clip:text;background-clip:text;-webkit-text-fill-color:transparent;color:transparent}}
.card{{background:var(--surface);border:1px solid var(--border);border-radius:20px;
  box-shadow:var(--card-sh)}}
.glass{{background:var(--glass-bg);border:1px solid var(--glass-bd);
  -webkit-backdrop-filter:blur(14px) saturate(160%);backdrop-filter:blur(14px) saturate(160%)}}
.caption{{margin-top:auto;color:var(--faint);font-size:{sc.caption}px;padding-top:18px}}

/* cover */
.cover{{justify-content:center}}
.cover-title{{font-family:var(--fh);font-size:{sc.cover}px;line-height:1.02;font-weight:800;
  letter-spacing:-.03em;max-width:84%}}
.cover-sub{{color:var(--muted);font-size:24px;line-height:1.45;margin-top:24px;max-width:62%}}
.cover-foot{{margin-top:40px;color:var(--muted);font-size:14px;letter-spacing:.04em;opacity:.85}}
.cover-orb{{position:absolute;right:-160px;bottom:-200px;width:560px;height:560px;border-radius:50%;
  background:radial-gradient(circle at 30% 30%,var(--primary),transparent 62%);
  filter:blur(20px);opacity:{orb_op};z-index:1}}

/* section divider */
.section{{justify-content:center}}
.section-num{{font-family:var(--fh);font-size:26px;font-weight:700;color:var(--primary);
  letter-spacing:.04em;margin-bottom:8px}}
.section-title{{font-family:var(--fh);font-size:{sc.section}px;line-height:1.05;font-weight:800;
  letter-spacing:-.02em;max-width:78%}}
.section-sub{{color:var(--muted);font-size:22px;margin-top:18px;max-width:60%;line-height:1.45}}

/* agenda */
.agenda{{margin-top:26px;display:flex;flex-direction:column;gap:6px}}
.agenda-row{{display:flex;align-items:center;gap:24px;padding:16px 8px;border-bottom:1px solid var(--border)}}
.agenda-n{{font-family:var(--fh);font-size:22px;font-weight:700;color:var(--primary);
  width:42px;font-variant-numeric:tabular-nums}}
.agenda-t{{font-size:24px;font-weight:500}}

/* kpi */
.kpi-row{{display:flex;gap:24px;margin-top:30px}}
/* flex:1 1 0 + min-width:0 lets cards shrink below their content width so the row
   never overflows the slide; the value font (var --kvf, set per-slide) keeps it legible. */
.kpi-card{{flex:1 1 0;min-width:0;padding:34px 30px}}
.kpi-value{{font-family:var(--fh);font-size:var(--kvf,72px);font-weight:800;line-height:1.04;
  letter-spacing:-.02em;overflow-wrap:break-word}}
.kpi-label{{color:var(--muted);font-size:18px;margin-top:14px;line-height:1.35;
  display:flex;flex-direction:column;gap:8px}}
.delta{{font-size:14px;font-weight:700;align-self:flex-start;padding:3px 10px;border-radius:99px}}
.delta.up{{color:#16C784;background:rgba(22,199,132,.12)}}
.delta.down{{color:#FF5C5C;background:rgba(255,92,92,.12)}}

/* stat */
.stat-wrap{{justify-content:center;align-items:flex-start}}
.stat-number{{position:relative;display:inline-block;font-family:var(--fh);font-size:{sc.stat}px;font-weight:800;line-height:.92;letter-spacing:-.04em}}
.stat-number::before{{content:"";position:absolute;left:-6%;top:-16%;width:112%;height:132%;
  background:radial-gradient(closest-side,var(--primary),transparent 72%);
  opacity:.16;filter:blur(26px);z-index:-1;pointer-events:none}}
.stat-context{{font-size:26px;line-height:1.45;max-width:60%;margin-top:22px;color:var(--text)}}

/* bento — height-constrained grid; tiles never spill past the slide.
   min-height:0 stops grid rows growing to content; overflow:hidden + the
   body line-clamp make over-long copy end with an ellipsis on a line. */
.bento{{margin-top:26px;display:grid;grid-template-columns:repeat(6,1fr);
  grid-auto-rows:1fr;gap:20px;flex:1;min-height:0}}
.tile{{padding:26px;display:flex;flex-direction:column;gap:10px;min-height:0;overflow:hidden}}
.tile.tall{{grid-row:span 2}}
.tile-ic{{width:50px;height:50px;border-radius:14px;display:flex;align-items:center;
  justify-content:center;color:var(--primary);flex:none;
  background:linear-gradient(135deg,{with_alpha(p.primary,.18)},{with_alpha(p.secondary,.14)});
  border:1px solid var(--glass-bd);margin-bottom:4px}}
.tile-title{{font-family:var(--fh);font-size:21px;font-weight:700;letter-spacing:-.01em;
  display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}}
.tile-body{{color:var(--muted);font-size:15.5px;line-height:1.5;
  display:-webkit-box;-webkit-line-clamp:8;-webkit-box-orient:vertical;overflow:hidden}}
/* 2-row grids (4–6 tiles): tighter boxes, ~5 body lines per tile */
.bento.d2{{gap:16px}}
.bento.d2 .tile{{padding:18px;gap:7px}}
.bento.d2 .tile-ic{{width:40px;height:40px;border-radius:11px;margin-bottom:2px}}
.bento.d2 .tile-title{{font-size:17px}}
.bento.d2 .tile-body{{font-size:13.5px;line-height:1.45;-webkit-line-clamp:5}}
/* 3-row grids (7–9 tiles): tightest, ~3 body lines per tile */
.bento.d3{{gap:12px}}
.bento.d3 .tile{{padding:14px;gap:5px}}
.bento.d3 .tile-ic{{width:34px;height:34px;border-radius:9px;margin-bottom:0}}
.bento.d3 .tile-title{{font-size:15px}}
.bento.d3 .tile-body{{font-size:12.5px;line-height:1.4;-webkit-line-clamp:3}}
/* dense bentos: compact the header to free vertical room for the tiles */
.pad.bento-dense{{padding:52px 84px}}
.pad.bento-dense .title{{font-size:28px;max-width:88%}}
.pad.bento-dense .kicker{{margin-bottom:12px}}
.pad.bento-dense .bento{{margin-top:18px}}

/* comparison table */
.cmp{{margin-top:26px;width:100%;border-collapse:separate;border-spacing:0;font-size:18px}}
.cmp th,.cmp td{{padding:16px 20px;text-align:center}}
.cmp th{{font-family:var(--fh);font-weight:700;font-size:18px;color:var(--text)}}
.cmp th:first-child,.cmp td.row-label{{text-align:left;color:var(--muted);font-weight:500}}
.cmp td.row-label{{font-weight:600;color:var(--text)}}
.cmp tbody tr:nth-child(odd) td{{background:{with_alpha(p.text,.03)}}}
.cmp .hl{{background:{with_alpha(p.primary,.12)} !important;color:var(--text)}}
.cmp th.hl{{color:var(--primary);border-top-left-radius:14px;border-top-right-radius:14px}}
.cmp tbody tr:last-child .hl{{border-bottom-left-radius:14px;border-bottom-right-radius:14px}}
.yes{{color:#16C784;display:inline-flex}} .no{{color:#FF6B6B;opacity:.7;display:inline-flex}}
.hb{{display:inline-flex;align-items:center;justify-content:center;color:var(--primary)}}

/* process */
.proc{{margin-top:36px;display:flex;align-items:stretch;gap:10px}}
.proc-step{{display:flex;align-items:center;gap:10px;flex:1 1 0;min-width:0}}
.proc-card{{padding:24px 22px;flex:1;min-width:0;height:100%;display:flex;flex-direction:column;gap:10px}}
.proc-n{{font-family:var(--fh);font-size:15px;font-weight:700;color:var(--primary);letter-spacing:.06em}}
.proc-title{{font-family:var(--fh);font-size:19px;font-weight:700;line-height:1.2}}
.proc-body{{color:var(--muted);font-size:14.5px;line-height:1.45}}
.proc-arrow{{color:var(--muted);opacity:.5;flex:0 0 auto}}

/* timeline */
.tl{{margin-top:30px;display:grid;grid-auto-flow:column;grid-auto-columns:1fr;gap:18px;
  flex:1;position:relative;min-height:0}}
.tl::before{{content:"";position:absolute;left:34px;right:34px;top:40px;height:2px;
  background:linear-gradient(90deg,var(--primary),var(--secondary));opacity:.5}}
.tl-item{{display:grid;grid-template-rows:26px 30px 1fr;justify-items:center;min-height:0}}
.tl-date{{font-family:var(--fh);font-size:16px;font-weight:700;color:var(--primary)}}
.tl-dot{{width:16px;height:16px;border-radius:50%;background:var(--primary);align-self:center;
  border:3px solid var(--bg);box-shadow:0 0 0 2px var(--primary);z-index:2}}
.tl-card{{padding:16px;width:100%;overflow:hidden;text-align:left}}
.tl-title{{font-family:var(--fh);font-size:17px;font-weight:700;line-height:1.2;margin-bottom:6px;
  display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}}
.tl-body{{color:var(--muted);font-size:13.5px;line-height:1.45;
  display:-webkit-box;-webkit-line-clamp:5;-webkit-box-orient:vertical;overflow:hidden}}

/* funnel */
.funnel{{margin-top:26px;flex:1;display:flex;flex-direction:column;align-items:center;
  justify-content:center;gap:10px;min-height:0}}
.fn-band{{flex:1;max-height:92px;min-height:42px;width:100%;display:flex;align-items:center;
  justify-content:space-between;padding:0 32px;border-radius:14px;color:#fff;
  background:linear-gradient(90deg,var(--primary),var(--secondary));box-shadow:var(--card-sh)}}
.fn-label{{font-family:var(--fh);font-size:18px;font-weight:700;display:flex;flex-direction:column;
  line-height:1.2}}
.fn-cap{{font-size:12.5px;font-weight:500;opacity:.88}}
.fn-val{{font-family:var(--fh);font-size:25px;font-weight:800;white-space:nowrap}}

/* pyramid */
.pyramid{{margin-top:26px;flex:1;display:flex;flex-direction:column;align-items:center;
  justify-content:center;gap:8px;min-height:0}}
.py-row{{flex:1;max-height:96px;min-height:42px;display:flex;flex-direction:column;
  align-items:center;justify-content:center;text-align:center;padding:6px 26px;border-radius:12px;
  color:#fff;background:linear-gradient(135deg,var(--primary),var(--secondary));overflow:hidden}}
.py-title{{font-family:var(--fh);font-size:18px;font-weight:700;line-height:1.15}}
.py-body{{font-size:12.5px;opacity:.9;line-height:1.35;margin-top:2px;
  display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}}

/* cycle */
.cycle-wrap{{flex:1;min-height:0;overflow:hidden;display:flex;align-items:center;justify-content:center;margin-top:8px}}
.cycle-wrap svg{{max-height:100%}}
.proc-step:last-child{{flex:1}}

/* diagram — the conceptual-graphic family (road/concentric/orbit/venn/…) */
.diagram-wrap{{flex:1;min-height:0;overflow:hidden;display:flex;align-items:center;
  justify-content:center;margin-top:10px}}
.diagram-wrap svg{{max-height:100%;width:100%}}
.gantt-wrap svg{{max-height:100%}}

/* dashboard — multi-metric tiles */
.dash{{margin-top:26px;display:grid;grid-template-columns:repeat(var(--dc),1fr);
  grid-auto-rows:1fr;gap:20px;flex:1;min-height:0}}
.dash-tile{{padding:24px 26px;display:flex;flex-direction:column;gap:8px;min-height:0;overflow:hidden}}
.dt-label{{color:var(--muted);font-size:14px;font-weight:600;text-transform:uppercase;letter-spacing:.1em}}
.dt-main{{display:flex;align-items:baseline;gap:12px}}
.dt-value{{font-family:var(--fh);font-weight:800;line-height:1;letter-spacing:-.02em;
  white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
.dash.d1 .dt-value{{font-size:60px}} .dash.d2 .dt-value{{font-size:44px}} .dash.d3 .dt-value{{font-size:32px}}
.dt-spark{{margin-top:auto}} .dt-spark svg{{width:100%;height:38px;display:block}}
.dt-target{{color:var(--muted);font-size:13px;margin-top:6px}}

/* table — styled data grid */
.tbl-wrap{{margin-top:24px;flex:1;min-height:0;overflow:hidden;display:flex}}
.dtbl{{width:100%;border-collapse:separate;border-spacing:0;align-self:flex-start}}
.dtbl th{{font-family:var(--fh);font-weight:700;padding:14px 18px;color:var(--text);
  border-bottom:2px solid var(--border)}}
.dtbl td{{padding:13px 18px;color:var(--text)}}
.dtbl.dense th{{padding:9px 14px}} .dtbl.dense td{{padding:8px 14px}}
.dtbl tbody tr:nth-child(odd) td{{background:{with_alpha(p.text,.03)}}}
.a-left{{text-align:left}} .a-center{{text-align:center}}
.a-right{{text-align:right;font-variant-numeric:tabular-nums}}

/* split */
.split{{flex-direction:row;align-items:center;gap:56px}}
.split-l{{flex:1.05}} .split-r{{flex:1;min-width:0}}
.lead{{font-size:21px;line-height:1.55;color:var(--muted);margin-top:18px;max-width:90%}}
.ticks{{list-style:none;margin-top:20px;display:flex;flex-direction:column;gap:14px}}
.ticks li{{display:flex;gap:12px;align-items:flex-start;font-size:18px;line-height:1.4}}
.ticks li svg{{color:var(--primary);flex:0 0 auto;margin-top:3px}}
.stack{{display:flex;flex-direction:column;gap:0}}
.stack-box{{display:flex;align-items:center;gap:16px;padding:20px 22px}}
.stack-ic{{width:44px;height:44px;border-radius:12px;display:flex;align-items:center;justify-content:center;
  color:var(--primary);background:{with_alpha(p.primary,.14)};flex:0 0 auto}}
.stack-title{{font-family:var(--fh);font-weight:700;font-size:18px}}
.stack-sub{{color:var(--muted);font-size:14px;margin-top:2px}}
.stack-tag{{margin-left:auto;font-size:12px;font-weight:700;color:var(--primary);
  background:{with_alpha(p.primary,.14)};padding:4px 10px;border-radius:99px;letter-spacing:.04em}}
.stack-join{{width:2px;height:22px;background:linear-gradient(var(--primary),var(--secondary));
  margin-left:43px;opacity:.5}}

/* chart */
.chart-box{{margin-top:24px;flex:1;min-height:0;overflow:hidden;padding:30px 34px;
  display:flex;align-items:center;justify-content:center}}
.chart-box svg{{max-height:100%}}
.radar-wrap{{display:flex;align-items:center;gap:30px;width:100%;height:100%;min-height:0;
  overflow:hidden;justify-content:center}}
.radar-wrap svg{{max-height:100%;width:auto}}
.legend{{display:flex;flex-direction:column;gap:12px}}
.leg{{display:flex;align-items:center;gap:9px;font-size:15px;color:var(--muted);font-weight:500}}
.leg i{{width:14px;height:14px;border-radius:5px;display:inline-block}}

/* pricing */
.pricing{{margin-top:30px;display:flex;gap:22px;align-items:stretch;flex:1}}
.price-card{{flex:1 1 0;min-width:0;padding:30px 28px;display:flex;flex-direction:column;position:relative}}
.price-card.featured{{border-color:var(--primary);box-shadow:0 0 0 1px var(--primary),
  0 20px 60px {with_alpha(p.primary,.25)}}}
.badge{{position:absolute;top:-13px;left:50%;transform:translateX(-50%);background:linear-gradient(105deg,var(--primary),var(--secondary));
  color:#fff;font-size:12px;font-weight:700;padding:5px 14px;border-radius:99px;letter-spacing:.04em}}
.price-name{{font-family:var(--fh);font-size:20px;font-weight:700}}
.price-amt{{margin:14px 0 6px;font-family:var(--fh);font-weight:800}}
.price-amt .grad-text{{font-size:var(--pvf,48px);letter-spacing:-.02em;overflow-wrap:break-word}}
.price-per{{color:var(--muted);font-size:15px;font-weight:500;margin-left:6px}}
.price-card .ticks{{margin-top:18px;flex:1}}
.price-card .ticks li{{font-size:15.5px}}
.price-cta{{margin-top:20px;text-align:center;padding:12px;border-radius:12px;font-weight:700;
  border:1px solid var(--border);color:var(--text)}}
.price-card.featured .price-cta{{background:linear-gradient(105deg,var(--primary),var(--secondary));
  color:#fff;border:none}}

/* quote */
.quote-wrap{{justify-content:center}}
.quote-mark{{font-family:var(--fh);font-size:140px;line-height:.6;font-weight:800;height:70px}}
.quote{{font-family:var(--fh);font-size:42px;line-height:1.28;font-weight:600;max-width:84%;
  letter-spacing:-.01em;margin-top:10px}}
.quote-by{{margin-top:28px;color:var(--muted);font-size:18px;letter-spacing:.02em}}

/* cta */
.cta{{justify-content:center;align-items:center;text-align:center}}
.cta-title{{font-family:var(--fh);font-size:60px;font-weight:800;letter-spacing:-.03em;
  line-height:1.05;max-width:84%}}
.cta-sub{{color:var(--muted);font-size:23px;margin-top:20px;max-width:62%;line-height:1.45}}
.cta-btn{{margin-top:34px;display:inline-flex;align-items:center;gap:10px;
  background:linear-gradient(105deg,var(--primary),var(--secondary));color:#fff;
  font-weight:700;font-size:18px;padding:15px 28px;border-radius:14px;
  box-shadow:0 14px 40px {with_alpha(p.primary,.35)}}}

@media print{{
  @page{{size:{pg_w}in {pg_h}in;margin:0}}
  html,body{{background:#fff}}
  .deck{{display:block;padding:0;gap:0}}
  .slot{{margin:0}}
  .slide{{zoom:1;border-radius:0;box-shadow:none;break-after:page;page-break-after:always;
    width:{W}px;height:{H}px}}
  .slide:last-child{{page-break-after:auto}}
  /* keep the PDF vector & small: filters/blends force full-page rasterisation */
  .grain{{display:none!important}}
  .glass{{background:var(--surface)!important;
    -webkit-backdrop-filter:none!important;backdrop-filter:none!important}}
  .cover-orb{{filter:none!important}}
  *{{-webkit-print-color-adjust:exact!important;print-color-adjust:exact!important}}
}}""" + _style_css(t, p, dark)


def _style_css(t: Theme, p, dark: bool) -> str:
    """Per-style CSS overrides appended after the base look. Driven by the
    theme's StyleSpec flags (background / card / heading / kicker / corners /
    grain / orb) so any combination of looks is possible. 'glow' is the base
    look, so it adds nothing."""
    style = getattr(t, "style", "glow")
    spec = STYLE_SPECS.get(style, STYLE_SPECS["glow"])
    if style == "glow":
        return ""
    out = [f".card{{border-radius:{spec.cr}px}}", f".slide{{border-radius:{spec.sr}px}}"]

    # ── background ──────────────────────────────────────────────────────────
    bg = spec.bg
    if bg == "flat":
        out.append(".bg-plain::before,.bg-feature::before{background:none}")
    elif bg == "grid":
        gl = with_alpha(p.text, 0.06 if dark else 0.09)
        b2 = with_alpha(p.secondary, 0.40 if dark else 0.16)
        grid = (f"linear-gradient({gl} 1px,transparent 1px),"
                f"linear-gradient(90deg,{gl} 1px,transparent 1px)")
        out.append(f".bg-plain::before,.bg-feature::before{{background-image:{grid};background-size:46px 46px}}")
        out.append(f".bg-feature::before{{background-image:"
                   f"radial-gradient(60% 80% at 100% 0%, {b2} 0%, transparent 55%),{grid};"
                   f"background-size:auto,46px 46px,46px 46px}}")
    elif bg == "wash":
        b1 = with_alpha(p.primary, 0.85 if dark else 0.42)
        b2 = with_alpha(p.secondary, 0.65 if dark else 0.36)
        soft = with_alpha(p.primary, 0.45 if dark else 0.20)
        out.append(f".bg-plain::before{{background:linear-gradient(135deg,{soft} 0%,transparent 60%)}}")
        out.append(f".bg-feature::before{{background:linear-gradient(135deg,{b1} 0%,transparent 55%),"
                   f"radial-gradient(75% 95% at 100% 110%,{b2} 0%,transparent 60%)}}")
    elif bg == "stars":
        out.append(f".slide{{background:radial-gradient(120% 90% at 50% 0%, {p.surface} 0%, {p.bg} 62%)}}")
        out.append(f".bg-plain::before,.bg-feature::before{{background-image:url(\"{STARS_SVG}\");"
                   f"background-size:cover;background-position:center}}")
    elif bg == "dream":
        b1 = with_alpha(p.primary, 0.55 if dark else 0.42)
        b2 = with_alpha(p.secondary, 0.50 if dark else 0.38)
        b3 = with_alpha(p.primary, 0.30 if dark else 0.20)
        blobs = (f"radial-gradient(60% 70% at 0% 0%, {b1} 0%, transparent 55%),"
                 f"radial-gradient(65% 75% at 100% 18%, {b2} 0%, transparent 55%),"
                 f"radial-gradient(75% 85% at 82% 112%, {b3} 0%, transparent 55%)")
        out.append(f".bg-plain::before,.bg-feature::before{{background:{blobs}}}")
    elif bg == "iris":
        g = (f"linear-gradient(120deg, {with_alpha(p.primary,0.50)} 0%, "
             f"{with_alpha(p.secondary,0.45)} 28%, rgba(236,72,153,0.34) 52%, "
             f"rgba(250,204,21,0.30) 76%, {with_alpha(p.primary,0.44)} 100%)")
        out.append(f".bg-plain::before,.bg-feature::before{{background:{g}}}")

    # ── decoration ──────────────────────────────────────────────────────────
    if not spec.grain:
        out.append(".grain{display:none}")
    if not spec.orb:
        out.append(".cover-orb{display:none}")

    # ── cards ───────────────────────────────────────────────────────────────
    if spec.card in ("solid", "flat"):
        out.append(".glass{background:var(--surface)!important;border-color:var(--border)!important;"
                   "-webkit-backdrop-filter:none!important;backdrop-filter:none!important}")
        if spec.card == "flat":
            out.append(".card,.glass{box-shadow:none!important}")
    elif spec.card == "outline":
        accent = style in ("neon", "edge")
        bd = with_alpha(p.primary, 0.55) if accent else with_alpha(p.text, 0.16 if dark else 0.14)
        sh = f"0 0 26px {with_alpha(p.primary, 0.22)}" if style == "neon" else "none"
        fill = with_alpha("#FFFFFF" if dark else p.text, 0.04) if style == "neon" else "transparent"
        out.append(f".card,.glass{{background:{fill}!important;border:1.5px solid {bd}!important;"
                   f"box-shadow:{sh}!important;-webkit-backdrop-filter:none!important;backdrop-filter:none!important}}")
    elif spec.card == "glass" and bg == "wash":
        gb = with_alpha("#FFFFFF", 0.10 if dark else 0.74)
        gd = with_alpha("#FFFFFF", 0.18) if dark else with_alpha(p.text, 0.06)
        out.append(f".glass{{background:{gb}!important;border-color:{gd}!important}}")
        out.append(".card,.glass{box-shadow:0 12px 34px rgba(0,0,0,.16)!important}")

    # ── kicker ──────────────────────────────────────────────────────────────
    if spec.kicker == "bar":
        out.append(".kdot{width:4px;height:15px;border-radius:2px}")
    elif spec.kicker == "pill":
        tint = with_alpha(p.primary, 0.20 if dark else 0.12)
        out.append(f".kicker{{background:{tint};padding:5px 13px;border-radius:999px;letter-spacing:.16em}}")
        out.append(".kdot{display:none}")

    # ── headings + primary button (solid vs the glow gradient) ──────────────
    if spec.head == "solid":
        fill = "var(--text)" if bg in ("wash", "iris") else "var(--primary)"
        out.append(f".grad-text{{background:none!important;-webkit-text-fill-color:{fill}!important;color:{fill}!important}}")
        out.append(".cta-btn{background:var(--primary)!important}")
    return "\n" + "\n".join(out) + "\n"


def _js(W: int, H: int) -> str:
    return (
        "const CW=%d,CH=%d;\n"
        "const fit=()=>{const s=Math.min((window.innerWidth-48)/CW,(window.innerHeight-48)/CH,1.4);\n"
        "  document.documentElement.style.setProperty('--s',Math.max(0.05,s));};\n"
        "window.addEventListener('resize',fit);fit();\n"
        "let i=0;const slides=[...document.querySelectorAll('.slot')];\n"
        "addEventListener('keydown',e=>{\n"
        "  if(['ArrowRight','ArrowDown',' ','PageDown'].includes(e.key)){i=Math.min(slides.length-1,i+1);slides[i].scrollIntoView({behavior:'smooth',block:'center'});e.preventDefault();}\n"
        "  if(['ArrowLeft','ArrowUp','PageUp'].includes(e.key)){i=Math.max(0,i-1);slides[i].scrollIntoView({behavior:'smooth',block:'center'});e.preventDefault();}\n"
        "});\n" % (W, H))

_DOC = """<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
{fonts}
<style>{css}</style>
</head><body>
<div class="deck">
{body}
</div>
<script>{js}</script>
</body></html>"""
