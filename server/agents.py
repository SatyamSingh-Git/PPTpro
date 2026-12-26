"""
Multi-agent deck generation — the depth engine.

A single one-shot LLM call spreads its attention across the whole deck, so every
slide ends up as a heading + one thin line. This pipeline fixes that by giving
each slide dedicated attention:

  1) ARCHITECT agent   — turns the prompt into a deck PLAN: a narrative arc where
     every slide has an action-title, a brief, and 3-6 SPECIFIC content points
     (real substance, not vague filler).
  2) WRITER agents     — one per slide, run in PARALLEL, each expands its slide's
     plan into rich, archetype-correct IR content with focused attention.
  3) ASSEMBLE          — stitch slides into a DeckIR, sanitize typography,
     auto-repair, validate. A failed slide falls back individually (one bad
     slide can never sink the whole deck).

`detail` (less | medium | detailed) scales slide count, points-per-slide and
body length. Everything runs on the configured provider via orchestrator._call_llm.
"""
from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed

import orchestrator
from critics import auto_repair
from ir import (ARCHETYPE_INFO, DIAGRAM_INFO, DIAGRAM_KINDS, DeckIR, SlideIR,
                validate_deck_structure, validate_slide)

ICONS = ("layers, shield, wand, target, bar, globe, type, palette, grid, gauge, "
         "code, check, x, arrow-right, rocket, zap, lock, users, chart, sparkles, "
         "heart, star, eye, clock")

# the exact `content` shape each writer must emit for its archetype
ARCH_SHAPE = {
    "cover":      '{"kicker": str, "title": str, "subtitle": str, "footer": str}',
    "section":    '{"num": "01", "title": str, "subtitle": str}',
    "agenda":     '{"kicker": str, "title": str, "items": [str, ...]}',
    "kpi":        '{"kicker": str, "title": str, "items": [{"value": "42%", "label": str, "delta": str, "up": true}], "caption": str}',
    "stat":       '{"kicker": str, "value": "73%", "context": str, "caption": str}',
    "bento":      '{"kicker": str, "title": str, "tiles": [{"icon": str, "title": str, "body": str}]}',
    "comparison": '{"kicker": str, "title": str, "columns": ["", "A", "B", "C"], "highlight": 1, "rows": [[label, val, val, val]]}',
    "process":    '{"kicker": str, "title": str, "steps": [{"title": str, "body": str}]}',
    "timeline":   '{"kicker": str, "title": str, "events": [{"date": str, "title": str, "body": str}]}',
    "funnel":     '{"kicker": str, "title": str, "stages": [{"label": str, "value": "120k", "caption": str}]}',
    "pyramid":    '{"kicker": str, "title": str, "layers": [{"title": str, "body": str}]}',
    "cycle":      '{"kicker": str, "title": str, "steps": [{"title": str, "body": str}]}',
    "diagram":    '{"kicker": str, "title": str, "diagram": "<kind>", "items": [{"label": str, "body": str, "value": str}]}',
    "dashboard":  '{"kicker": str, "title": str, "tiles": [{"label": str, "value": "$1.2M", "delta": "12%", "up": true, "target": str, "spark": [num, ...], "kind": "line"}], "caption": str}',
    "table":      '{"kicker": str, "title": str, "columns": [{"label": str, "align": "left|center|right"}], "rows": [[cell, ...]], "emphasis": [{"r": int, "c": int, "style": "strong|good|bad|accent"}], "caption": str}',
    "gantt":      '{"kicker": str, "title": str, "scale": {"start": "2025-01-01", "end": "2025-06-30", "unit": "month"}, "tasks": [{"label": str, "start": "2025-01-01", "end": "2025-02-15", "track": str, "milestone": false}], "caption": str}',
    "split":      '{"kicker": str, "title": str, "body": [str, ...], "visual": {"kind": "stack", "items": [{"icon": str, "title": str, "sub": str, "tag": str}]}}',
    "chart":      '{"kicker": str, "title": str, "chart": "bar", "cats": [str], "values": [num], "fmt": "0", "caption": str}',
    "pricing":    '{"kicker": str, "title": str, "plans": [{"name": str, "price": str, "period": str, "features": [str], "featured": false, "cta": str}]}',
    "quote":      '{"quote": str, "attribution": str}',
    "cta":        '{"kicker": str, "title": str, "subtitle": str, "button": str}',
}

# When the architect picks `chart`, the writer chooses the best chart TYPE and
# emits that type's data shape (validated downstream).
CHART_GUIDE = (
    "This is a `chart` slide — pick the chart TYPE that best fits the data and emit "
    "THAT type's shape (not necessarily bar):\n"
    '  bar   — compare categories: {"chart":"bar","cats":[str],"values":[num],"fmt":"0"}\n'
    '  line  — a trend over ordered time: {"chart":"line","labels":[str],"values":[num]}\n'
    '  area  — a trend where the magnitude matters: {"chart":"area","labels":[str],"values":[num],"fmt":"0"}\n'
    '  pie   — share of a whole, up to 6 parts: {"chart":"pie","segments":[{"label":str,"value":num}]}\n'
    '  donut — share of a whole with a headline: {"chart":"donut","segments":[{"label":str,"value":num,"color":"#7C5CFF"}],"center":str,"center_sub":str}\n'
    '  radar — compare 3-6 attributes across options: {"chart":"radar","axes":[str],"series":[{"name":str,"values":[num],"color":"#7C5CFF"}],"vmax":num}\n'
    '  scatter — correlation on two numeric axes: {"chart":"scatter","points":[{"x":num,"y":num,"label":str}],"xlabel":str,"ylabel":str}\n'
    '  bubble — scatter + a 3rd magnitude (size): {"chart":"bubble","points":[{"x":num,"y":num,"r":num,"label":str}],"xlabel":str,"ylabel":str}\n'
    '  stacked / stacked100 — composition across categories: {"chart":"stacked","cats":[str],"series":[{"name":str,"values":[num]}]} (use "stacked100" to normalise to 100%)\n'
    '  slope — before/after change per item: {"chart":"slope","left":str,"right":str,"series":[{"name":str,"start":num,"end":num}]}\n'
    '  combo — two metrics, columns + a line (dual axis): {"chart":"combo","cats":[str],"bars":{"name":str,"values":[num]},"line":{"name":str,"values":[num]}}\n'
    '  waterfall — running total of +/- drivers: {"chart":"waterfall","steps":[{"label":str,"value":num(signed),"type":"delta"|"total"}]} (first & last usually "total")\n'
    '  tornado — mirrored bars / population pyramid: {"chart":"tornado","cats":[str],"left":{"name":str,"values":[num]},"right":{"name":str,"values":[num]}} (values are positive magnitudes)\n'
    '  candlestick — OHLC price periods: {"chart":"candlestick","cats":[str],"ohlc":[{"o":num,"h":num,"l":num,"c":num}]}\n'
    '  heatmap — value-shaded grid over 2 axes: {"chart":"heatmap","xlabels":[str],"ylabels":[str],"matrix":[[num per col] per row]}\n'
    '  dumbbell — the gap between two values per row: {"chart":"dumbbell","items":[{"label":str,"a":num,"b":num}],"a_label":str,"b_label":str}\n'
    '  lollipop — a lighter bar for top-N ranking: {"chart":"lollipop","cats":[str],"values":[num]}\n'
    '  marimekko — variable-width stacked columns: {"chart":"marimekko","cats":[str],"weights":[num],"series":[{"name":str,"values":[num]}]}\n'
    "Always include \"kicker\", \"title\" and a \"caption\" naming the (illustrative) source. "
    "Use round, clearly-illustrative numbers — never invent precise fake statistics."
)

# The full conceptual-graphic menu — shown to the ARCHITECT so it can match the
# right visual metaphor to each idea (the `diagram` archetype's value).
DIAGRAM_MENU = "\n".join(f"      * {k} -> {DIAGRAM_INFO[k]}" for k in DIAGRAM_KINDS)

# Shown to the WRITER once the architect has chosen `diagram`. Compact: the
# universal item shape + the handful of kinds that take special fields.
DIAGRAM_GUIDE = (
    "This is a `diagram` slide — a conceptual graphic (NOT a chart). Use the chosen kind "
    "(or pick the best-fitting one), then fill `items` with 3-6 entries:\n"
    '  shape: {"diagram":"<kind>","items":[{"label":str,"body":"a SHORT phrase","value":"opt. short number"}]}\n'
    f"  kinds: {', '.join(DIAGRAM_KINDS)}\n"
    "Special fields by kind:\n"
    '  quadrant -> add "axes":{"x":["low","high"],"y":["low","high"]} and per-item "q":0-3 (0=TL,1=TR,2=BR,3=BL)\n'
    '  venn     -> 2-3 items + optional "overlap":str (or "style":"linear" for side-by-side circles)\n'
    '  versus   -> EXACTLY 2 items, each with a "body" making its case\n'
    '  hub      -> "dir":"out" for radiating IDEAS, "dir":"in" for converging INPUTS\n'
    '  bullet   -> items with "value" and "target" (+ optional "max", "bands":[num,num,num])\n'
    '  swot     -> EXACTLY 4 items in order Strengths, Weaknesses, Opportunities, Threats; each a "label" + "points":[str,...]\n'
    '  gauge    -> ONE item with "value" (+ optional "max" default 100, "target"); "label" names the metric\n'
    '  org      -> a FLAT items list where each item has "parent": <index of its parent item> (the root omits parent or uses -1); optional "body" = a role/subtitle\n'
    "Ordering: concentric / bullseye / iceberg / funnel3d / pyramid3d / arrow_bars / steps read "
    "MOST-prominent (broadest / top / biggest) FIRST. Keep each label 1-4 words; the body a short phrase."
)

# Per-archetype shaping hints (item counts / ordering) for the new visual blocks.
ARCH_NOTE = {
    "timeline": "Use 3-5 chronological events. \"date\" is a SHORT label (e.g. \"2024\", \"Q3\", \"Day 1\").",
    "funnel":   "Use 3-5 stages ordered widest→narrowest (most→fewest). \"value\" is a short number (e.g. \"120k\", \"38%\").",
    "pyramid":  "Use 3-5 layers ordered APEX-FIRST (top, narrowest) to BASE-LAST (bottom, widest).",
    "cycle":    "Use 3-6 steps that form a repeating LOOP. Keep each title 1-3 words and the body very short (a phrase).",
}

DETAIL = {
    "less": {
        "slides": "8-10", "points": "2-3",
        "body": "a short, punchy phrase",
        "density": "lean — minimum words, maximum signal"},
    "medium": {
        "slides": "10-12", "points": "3-4",
        "body": "one full, specific sentence",
        "density": "balanced — substantive but tight"},
    "detailed": {
        "slides": "13-16", "points": "4-6",
        "body": "2-3 full sentences with concrete specifics, an example, and a number where it helps",
        "density": "rich and thorough — a reader should learn real specifics from every slide"},
}


def _detail(detail: str) -> dict:
    return DETAIL.get(detail, DETAIL["medium"])


# ---------------------------------------------------------------------------
# 1) architect
# ---------------------------------------------------------------------------
_ARCHITECT_SYS = (
    "You are a world-class deck strategist and management consultant. You design "
    "presentations with deep, specific, substantive content — never generic filler. "
    "Every slide makes ONE claim and backs it with concrete specifics: mechanisms, "
    "names, comparisons, round illustrative numbers. You think in action titles "
    "(claims), pyramid principle, and a clean narrative arc. You COMPOSE the deck as a "
    "sequence — open strong, divide with sections, peak on the key stat/visual, close with a "
    "clear CTA — and you VARY the rhythm (never the same archetype twice in a row; alternate "
    "dense and breathing slides) so it feels designed, not generated. Match every idea to the "
    "archetype it truly IS, and keep each slide to one tight, glanceable claim."
)


def _architect(prompt: str, audience: str, detail: str, slides: int = 0,
               brief: str = "", sources: list | None = None) -> dict | None:
    d = _detail(detail)
    archs = "/".join(ARCHETYPE_INFO.keys())
    count = (f"EXACTLY {slides} slides" if slides and slides > 0
             else f"{d['slides']} slides")
    research_block = ""
    if brief:
        nsrc = len(sources or [])
        research_block = f"""
RESEARCH (cited sources [1]..[{nsrc}]). GROUND every claim and number in this material;
prefer these REAL facts/figures over generic filler; do NOT state numbers not supported here.
When a slide uses a researched fact, attribute it in that slide's "caption" as 'Source: [n]':
\"\"\"
{brief}
\"\"\"
"""
    user = f"""Design a DECK PLAN for this request. Audience: {audience}.

REQUEST:
\"\"\"
{prompt}
\"\"\"
{research_block}
Output ONLY JSON, no prose:
{{
 "title": str, "subtitle": str, "author": str,
 "slides": [
   {{"archetype": "<one of {archs}>",
     "diagram": "<ONLY if archetype is 'diagram': the kind from the diagram menu below; otherwise omit>",
     "title": "<an ACTION TITLE — a complete claim, not a topic label>",
     "brief": "<the one thing this slide must prove, in a sentence>",
     "points": ["<{d['points']} SPECIFIC, substantive facts/arguments the writer MUST cover — real specifics (mechanisms, named examples, round numbers), never vague>"]}}
 ]
}}

Rules:
- {count}. First slide = cover, last = cta. Put a `section` divider before each major part.
- MATCH THE VISUAL TO THE IDEA — whenever content fits a data/flow visual, USE it instead of
  a plain list (this is what makes the deck feel designed, not typed):
    * timeline  -> a sequence of DATED milestones (roadmap, history, rollout)
    * funnel    -> stages with shrinking quantities (conversion, pipeline, drop-off)
    * pyramid   -> a hierarchy or foundation->apex (priorities, strategy layers, Maslow)
    * cycle     -> a repeating LOOP / flywheel (3-6 steps that feed back to the start)
    * process   -> linear steps that do NOT loop
    * chart     -> real quantitative data (the writer picks bar/line/area/pie/donut/radar)
    * diagram   -> a CONCEPTUAL graphic (no numbers needed) — pick a `kind` from the menu below
                   and put it in the slide's "diagram" field. This is the richest visual family;
                   reach for it often when an idea is a structure/relationship/journey, e.g.
                   a roadmap (road), an ecosystem (orbit/cluster), interlocking forces (gears),
                   overlap (venn), a 2x2 trade-off (quadrant), what's hidden (iceberg),
                   pillars of a strategy (pillars), nested layers (concentric/layers).
    * kpi/stat  -> headline metrics; comparison -> options across criteria; bento -> 4-6 parallel points
  Pick the archetype that genuinely fits each idea and VARY them across the deck — never
  more than two of the same archetype in a row, and prefer these rich visuals over bare sections.
  Use at least 2-3 `diagram` slides (different kinds) in a deck of 10+ slides.

  DIAGRAM KINDS (use the kind's NAME in the "diagram" field):
{DIAGRAM_MENU}
- The `points` are the most important field: they carry the substance so the deck
  is never "just headings". Be concrete and {d['density']}.
- Do not invent precise fake statistics; keep numbers round and clearly illustrative."""
    try:
        text = orchestrator._call_llm(orchestrator.provider(), _ARCHITECT_SYS, user)
        return orchestrator._extract_json(text)
    except Exception:  # noqa: BLE001
        return None


# ---------------------------------------------------------------------------
# 2) writer (one per slide, parallel) — SPECIALIZED ROLES
#
# As the visual vocabulary grew, one generic writer doing copy AND structure
# started to degrade complex slides. So the writer is split into two roles, each
# routed by archetype:
#   * COPY writer       — text-led slides (cover, bento, split, agenda, quote…)
#   * VISUAL designer    — structure-led slides (diagram, chart, comparison,
#     timeline, funnel, pyramid, cycle). These also get a one-shot SELF-REPAIR
#     pass: a malformed visual is fixed in place instead of silently collapsing
#     to a plain fallback — which is what used to quietly lower the quality bar.
# ---------------------------------------------------------------------------
# Compact design-taste rules (docs/design-playbook.md distilled) so output is COMPOSED, not
# just structurally valid. Kept short to respect the DeepSeek token budget.
#
# IMPORTANT: the word budget is DETAIL-AWARE. A flat "<=12 words / never pad" cap
# was crushing "medium" (standard) decks down to "concise" thinness regardless of
# the detail the user asked for. The caps now scale with detail so "standard" gets
# full sentences again, while taste (one idea/slide, hierarchy, concrete, no filler)
# stays constant.
_TASTE_CAPS = {
    "less":     "keep each body to a short, punchy phrase (<=12 words); bullets <=12 words and <=6 of them",
    "medium":   "write each body as one full, specific sentence (~15-22 words); bullets <=18 words and <=6 of them",
    "detailed": "write each body as 2-3 full sentences with a concrete example and a round number "
                "(~30-45 words); bullets <=24 words and <=8 of them",
}


def _taste(detail: str) -> str:
    cap = _TASTE_CAPS.get(detail, _TASTE_CAPS["medium"])
    return (
        "\n\nDESIGN TASTE — make it world-class, not just correct:\n"
        "- ONE idea per slide: the title states the claim, the body proves it. Match the copy to the "
        f"requested depth — {cap}. No filler and no padding — but at this depth, BACK the claim with real "
        "substance (a mechanism, a named example, a round illustrative number); don't leave it thin. If a "
        "slide truly needs more than the depth allows, it should have been two slides.\n"
        "- Build hierarchy by SIZE then WEIGHT then SPACING (colour last); give each slide ONE focal point.\n"
        "- Be concrete and specific (names, mechanisms, round illustrative numbers) — never vague filler."
    )


# Anti-laziness: the model must ship FINISHED content, never a plan/placeholder.
_NO_LAZY = (
    " Output the FINISHED content only — every field holds real, specific, final text. "
    "Never emit placeholders, 'lorem ipsum', 'TODO', 'example', ellipses-as-content, or "
    "meta-commentary ('I will…', 'here is…'). Respect each field's length limit; if asked "
    "to shorten, rewrite tighter while keeping the meaning — do not truncate mid-word.")


def _writer_sys(detail: str) -> str:
    return (
        "You are an expert presentation writer. You turn a slide plan into rich, "
        "specific, concrete slide content — real substance, never one-word filler. "
        "You follow the requested JSON shape for the archetype EXACTLY. Use only "
        "straight quotes (') and hyphens (-) — never smart quotes or em-dashes."
        + _NO_LAZY + _taste(detail)
    )


def _visual_writer_sys(detail: str) -> str:
    return (
        "You are a presentation INFORMATION DESIGNER. Given a slide plan you pick the "
        "clearest visual structure and emit precise, well-formed data for it — the right "
        "number of items, real concrete labels, correctly ordered — so the graphic renders "
        "perfectly the first time. Every required field present and non-empty. You follow "
        "the archetype's JSON shape EXACTLY. Straight quotes (') and hyphens (-) only."
        + _NO_LAZY + _taste(detail)
    )

# Structure-led archetypes: get the designer role + a self-repair retry.
_VISUAL_ARCHES = {"diagram", "chart", "comparison", "timeline", "funnel", "pyramid",
                  "cycle", "dashboard", "table", "gantt"}

# ---- overflow / length validation (fed back into the self-repair loop) -------
# Schema-validation (validate_slide) proves a slide is *renderable*; this proves
# it FITS — a slide whose text blows past its box reads as broken even though it's
# structurally valid. Borrowed from Presenton's "maxLength → shorten and retry":
# overflow is surfaced as an actionable error so the model self-corrects ("…is 210
# chars (max 170) — shorten it"). body-like caps scale with the requested detail.
_BODY_CAP = {"less": 110, "medium": 175, "detailed": 250}
# placeholder/lazy tokens that must never survive into finished content
_LAZY_RE = re.compile(r"\b(lorem ipsum|todo|tbd|placeholder|your text here|insert .*here|"
                      r"i will|i'll |here is|here's the|as an ai)\b", re.I)


def _overflow_problems(slide: SlideIR, detail: str = "medium") -> list[str]:
    c = slide.content or {}
    arch = slide.archetype
    cap = _BODY_CAP.get(detail, _BODY_CAP["medium"])
    out: list[str] = []

    def chk(label: str, val, n: int) -> None:
        if isinstance(val, str) and len(val) > n:
            out.append(f"{label} is {len(val)} chars (max {n}) - shorten it")

    chk("title", c.get("title"), 80)
    chk("subtitle", c.get("subtitle"), 150)
    chk("kicker", c.get("kicker"), 32)
    chk("caption", c.get("caption"), 140)
    if arch == "stat":
        chk("value", c.get("value"), 14)
        chk("context", c.get("context"), 180)
    if arch == "quote":
        chk("quote", c.get("quote"), 260)
    for i, t in enumerate(c.get("tiles", []) or [], 1):
        if isinstance(t, dict):
            chk(f"tile {i} title", t.get("title"), 46)
            chk(f"tile {i} body", t.get("body"), cap)
    for key in ("steps", "layers"):
        for i, s in enumerate(c.get(key, []) or [], 1):
            if isinstance(s, dict):
                chk(f"{key[:-1]} {i} title", s.get("title"), 46)
                chk(f"{key[:-1]} {i} body", s.get("body"), cap)
    for i, it in enumerate(c.get("items", []) or [], 1):
        if isinstance(it, str):
            chk(f"item {i}", it, max(cap, 100))
    for i, b in enumerate(c.get("body", []) or [], 1):
        if isinstance(b, str):
            chk(f"body line {i}", b, cap)
    for i, e in enumerate(c.get("events", []) or [], 1):
        if isinstance(e, dict):
            chk(f"event {i} title", e.get("title"), 64)
    # count overflows — too many items also breaks the layout
    if arch == "agenda" and len(c.get("items", []) or []) > 7:
        out.append(f"too many items ({len(c['items'])}) - keep 7 or fewer")
    if arch == "bento" and len(c.get("tiles", []) or []) > 6:
        out.append(f"too many tiles ({len(c['tiles'])}) - keep 6 or fewer")
    # lazy/placeholder text anywhere in the slide
    blob = " ".join(t for _, t in _walk_texts(c))
    if _LAZY_RE.search(blob):
        out.append("contains placeholder/meta text - replace with real finished content")
    return out


def _walk_texts(val, _key=""):
    """Yield (key, text) for every string in a nested content structure."""
    if isinstance(val, str):
        yield _key, val
    elif isinstance(val, dict):
        for k, v in val.items():
            yield from _walk_texts(v, k)
    elif isinstance(val, (list, tuple)):
        for v in val:
            yield from _walk_texts(v, _key)

# Transparency: slides that fell back to the plan-skeleton in the LAST multiagent
# run (a writer thread failed). Read by orchestrator.last_run / the UI banner.
last_fallback_count = 0


def _writer_note(arch: str, kind_hint: str = "") -> str:
    if arch == "chart":
        return CHART_GUIDE
    if arch == "diagram":
        if kind_hint:
            return (f"The architect chose the diagram kind `{kind_hint}` — use it unless it "
                    f"genuinely doesn't fit the content.\n" + DIAGRAM_GUIDE)
        return DIAGRAM_GUIDE
    return ARCH_NOTE.get(arch, "")


def _write_slide(ps: dict, ctx: dict) -> SlideIR | None:
    arch = ps.get("archetype")
    if arch not in ARCH_SHAPE:
        return None
    d = ctx["d"]
    detail = ctx.get("detail", "medium")        # detail-aware taste (full sentences at 'medium')
    shape = ARCH_SHAPE[arch]
    kind_hint = ps.get("diagram", "") if arch == "diagram" else ""
    note = _writer_note(arch, kind_hint)
    points = "\n".join(f"- {p}" for p in (ps.get("points") or []))
    visual = arch in _VISUAL_ARCHES
    sys = _visual_writer_sys(detail) if visual else _writer_sys(detail)
    base = f"""Deck: "{ctx['title']}"  ·  audience: {ctx['audience']}
Write the content for ONE slide of this deck.

Archetype: {arch}
Working title: {ps.get('title', '')}
This slide must convey: {ps.get('brief', '')}
Cover these points with depth and specifics:
{points}

Output ONLY the JSON `content` object for a `{arch}` slide, EXACTLY this shape:
{shape}
{note}

Guidance:
- Each body/description should be {d['body']}. Be {d['density']}.
- icons (when the shape has an "icon") come from: {ICONS}
- Keep the title an action title (a claim). Don't invent precise fake numbers.
- A reader should learn something specific from this slide — not just read a heading."""

    prompt = base
    problems = ["no response"]
    best: SlideIR | None = None               # a structurally-valid slide (maybe a bit long)
    for _ in range(3 if visual else 2):       # self-repair passes (structure + overflow)
        try:
            text = orchestrator._call_llm(orchestrator.provider(), sys, prompt)
            content = orchestrator._extract_json(text)
        except Exception:  # noqa: BLE001
            return best                        # keep any valid earlier attempt
        if isinstance(content, dict):
            if ps.get("title") and "title" in shape and not content.get("title"):
                content["title"] = ps["title"]
            if arch == "diagram" and kind_hint and not content.get("diagram"):
                content["diagram"] = kind_hint
            try:
                slide = SlideIR(archetype=arch, content=_sanitize(content))
                problems = validate_slide(slide)            # structural (hard)
                if not problems:
                    overflow = _overflow_problems(slide, detail)   # fit/length (soft)
                    if not overflow:
                        return slide                        # perfect
                    best = slide                            # valid but long — keep, retry to tighten
                    problems = overflow
            except Exception:  # noqa: BLE001
                problems = [f"invalid JSON for a {arch} slide"]
        else:
            problems = ["the model did not return a JSON object"]
        prompt = (base + f"\n\nYOUR PREVIOUS ANSWER NEEDS FIXING ({'; '.join(problems)[:220]}). "
                  f"Return corrected JSON matching the {arch} shape exactly.")
    return best          # a slightly-long valid slide beats the plan-skeleton fallback


# ---------------------------------------------------------------------------
# 3) assemble
# ---------------------------------------------------------------------------
def _fallback_slide(ps: dict) -> SlideIR:
    """Keep a slide's content even if its writer failed — never lose substance."""
    arch = ps.get("archetype", "split")
    title = ps.get("title", "Slide")
    brief = ps.get("brief", "")
    pts = [p for p in (ps.get("points") or []) if p] or ([brief] if brief else ["—"])
    if arch == "cover":
        return SlideIR(archetype="cover", content={"title": title, "subtitle": brief})
    if arch == "section":
        return SlideIR(archetype="section", content={"num": "", "title": title, "subtitle": brief})
    if arch == "cta":
        return SlideIR(archetype="cta", content={"title": title, "subtitle": brief, "button": "Learn more"})
    if arch == "quote":
        return SlideIR(archetype="quote", content={"quote": title, "attribution": ""})
    if arch == "stat":
        return SlideIR(archetype="stat", content={"value": "—", "context": brief or title})
    # default: a split that preserves the points as body
    return SlideIR(archetype="split", content={
        "title": title, "body": pts[:6],
        "visual": {"kind": "stack", "items": [
            {"icon": "check", "title": (p[:26] or "Point"), "sub": "", "tag": ""} for p in pts[:3]]}})


_PUNCT = {"’": "'", "‘": "'", "“": '"', "”": '"',
          "–": "-", "—": "-", "…": "...", " ": " ",
          " ": " ", " ": " "}


def _san(s: str) -> str:
    for k, v in _PUNCT.items():
        s = s.replace(k, v)
    return s


def _sanitize(obj):
    if isinstance(obj, str):
        return _san(obj)
    if isinstance(obj, list):
        return [_sanitize(x) for x in obj]
    if isinstance(obj, dict):
        return {k: _sanitize(v) for k, v in obj.items()}
    return obj


# ---------------------------------------------------------------------------
# Per-slide AI editor — revises ONE slide on a user instruction
# ---------------------------------------------------------------------------
_EDITOR_SYS = (
    "You are an expert presentation editor. You revise ONE slide per the user's "
    "instruction — its copy AND/OR its visual design — changing only what they ask "
    "and preserving everything else. You always return valid JSON for the slide. "
    "Use only straight quotes (') and hyphens (-) — never smart quotes or em-dashes."
    + _NO_LAZY
)

# Per-slide visual override the editor may emit. Validated before use so the
# model can never inject arbitrary CSS.
_DESIGN_HEX = re.compile(r"^#[0-9A-Fa-f]{3}([0-9A-Fa-f]{3})?$")
_DESIGN_COLORS = ("accent", "accent2", "heading_color", "text_color", "bg_color", "surface_color")
_DESIGN_BG = {"circular", "gradient", "grid", "stars"}
_DESIGN_GUIDE = (
    'You may ALSO restyle THIS slide via an optional "design" object (OMIT it for pure copy edits):\n'
    '  {"accent":"#RRGGBB","accent2":"#RRGGBB","heading_color":"#RRGGBB","text_color":"#RRGGBB",'
    '"bg_color":"#RRGGBB","surface_color":"#RRGGBB","bg":"circular|gradient|grid|stars|none"}\n'
    "  - colour requests (\"make the heading yellow\", \"green accent\", \"dark background\") -> set the matching #RRGGBB hex.\n"
    "  - background requests (\"add a circular gradient\", \"add a subtle grid\", \"starfield\") -> set \"bg\"; use \"none\" to remove it.\n"
    "  - \"more professional / minimal\" -> neutral accent + bg:\"none\"; \"more vibrant / fun\" -> brighter accent + a bg effect.\n"
    "  - HARMONY: keep colours within the theme's family — an on-brand, confident hue, never a clashing neon; "
    "\"more vibrant / muted\" should adjust SATURATION, not introduce a foreign palette. Use <=3 colours doing "
    "real work and let colour carry meaning (accent = the focal point), not decoration.\n"
    "  - keep design keys you are NOT changing exactly as given (they are already applied). Use #RRGGBB hex only."
)


def _merge_design(existing: dict, raw) -> dict:
    """Validate + merge the model's design object onto the slide's current one."""
    merged = dict(existing or {})
    if not isinstance(raw, dict):
        return merged
    for k in _DESIGN_COLORS:
        v = raw.get(k)
        if isinstance(v, str) and _DESIGN_HEX.match(v.strip()):
            merged[k] = v.strip().upper()
    bg = raw.get("bg")
    if isinstance(bg, str):
        b = bg.strip().lower()
        if b in _DESIGN_BG:
            merged["bg"] = b
        elif b in ("none", "", "off"):
            merged.pop("bg", None)
    return merged


def edit_slide(slide: SlideIR, command: str, title: str = "",
               audience: str = "general") -> tuple[SlideIR, bool, str]:
    """Apply a free-text instruction to a single slide. Returns
    (new_or_same_slide, changed, message). Never raises; on any failure the
    original slide is returned unchanged so one bad edit can't corrupt the deck."""
    command = (command or "").strip()
    if not command:
        return slide, False, "Type what you want to change."
    if not orchestrator.has_llm():
        return slide, False, "Per-slide AI editing needs an AI provider (set DEEPSEEK_API_KEY)."
    arch = slide.archetype
    archs = "/".join(ARCHETYPE_INFO.keys())
    # the FULL shape catalog — so if the instruction switches the archetype
    # (e.g. "turn into a chart / timeline"), the model still emits a valid shape.
    catalog = "\n".join(f"  - {k}: {v}" for k, v in ARCH_SHAPE.items())
    cur_hint = (CHART_GUIDE if arch == "chart"
                else DIAGRAM_GUIDE if arch == "diagram"
                else ARCH_NOTE.get(arch, ""))
    current = json.dumps({"archetype": arch, "content": slide.content,
                          "design": slide.design or {}}, ensure_ascii=False)
    base = f"""Deck: "{title}"  ·  audience: {audience}
Here is ONE slide of the deck as JSON:
{current}

Apply this instruction to THIS slide only:
\"\"\"
{command}
\"\"\"

Return ONLY the updated slide as JSON: {{"archetype": "<one of {archs}>", "content": {{...}}, "design": {{...}}}}
Rules:
- Keep the SAME archetype ("{arch}") UNLESS the instruction clearly asks for a different layout or
  visual (e.g. "turn into a chart", "make it a timeline", "show as a graphic").
- WHATEVER archetype you output, its "content" MUST match that archetype's shape EXACTLY from this
  catalog (every required field present and non-empty):
{catalog}
- If you output a `chart`, choose the chart type and use its exact data shape: {CHART_GUIDE}
- If you output a `diagram` (e.g. "show as a graphic / roadmap / venn / orbit"), pick a kind and shape it: {DIAGRAM_GUIDE}
- {cur_hint}
{_DESIGN_GUIDE}
- Change only what the instruction asks; keep other fields. Use round, illustrative numbers only."""

    tried = arch
    problems = ["no response"]
    prompt = base
    best: SlideIR | None = None              # structurally-valid candidate (maybe long)
    for _ in range(3):                       # self-repair retries (structure + overflow)
        try:
            text = orchestrator._call_llm(orchestrator.provider(), _EDITOR_SYS, prompt)
            data = orchestrator._extract_json(text)
        except Exception as e:  # noqa: BLE001
            if best is not None:
                return best, True, "Slide updated"
            return slide, False, f"Edit failed: {e}"
        content, new_arch = None, None
        if isinstance(data, dict):
            if isinstance(data.get("content"), dict):
                content, new_arch = data["content"], data.get("archetype")
            else:
                content = {k: v for k, v in data.items() if k != "archetype"}
                new_arch = data.get("archetype")
            if not (isinstance(new_arch, str) and new_arch in ARCH_SHAPE):
                new_arch = arch
            tried = new_arch
            design = _merge_design(slide.design, data.get("design"))
            if isinstance(content, dict) and content:
                try:
                    cand = SlideIR(archetype=new_arch, content=_sanitize(content),
                                   notes=slide.notes, design=design,
                                   media=[dict(m) for m in (slide.media or [])],
                                   bg_image=slide.bg_image or "", bg_scrim=slide.bg_scrim or 0)
                    problems = validate_slide(cand)            # structural (hard)
                    if not problems:
                        overflow = _overflow_problems(cand)    # fit/length (soft)
                        if not overflow:
                            return cand, True, "Slide updated"
                        best = cand                            # valid but long — keep, retry to tighten
                        problems = overflow
                except Exception:  # noqa: BLE001
                    problems = [f"invalid JSON for a {new_arch} slide"]
            else:
                problems = ["the model returned no slide content"]
        else:
            problems = ["the model did not return a JSON object"]
        prompt = (base + f"\n\nYOUR PREVIOUS ANSWER NEEDS FIXING ({'; '.join(problems)[:220]}). "
                  f"Return corrected JSON for a valid `{tried}` slide.")
    if best is not None:                     # accept a slightly-long but valid edit
        return best, True, "Slide updated"
    detail = '; '.join(problems)[:160]
    return slide, False, (f"Couldn't apply that — the AI produced an invalid {tried} slide ({detail}). "
                          "Try rephrasing, e.g. 'turn into a bar chart comparing the three options'.")


def edit_slides(slides: list[SlideIR], command: str, title: str = "",
                audience: str = "general") -> list[tuple[SlideIR, bool, str]]:
    """Apply the SAME instruction to several slides in parallel (used when the
    user scopes a change to 'all' / a selection). Order is preserved."""
    out: list[tuple[SlideIR, bool, str] | None] = [None] * len(slides)
    if not slides:
        return []
    with ThreadPoolExecutor(max_workers=6) as ex:
        futs = {ex.submit(edit_slide, s, command, title, audience): i for i, s in enumerate(slides)}
        for f in as_completed(futs):
            i = futs[f]
            try:
                out[i] = f.result()
            except Exception as e:  # noqa: BLE001
                out[i] = (slides[i], False, f"failed: {e}")
    return [r if r is not None else (slides[i], False, "failed") for i, r in enumerate(out)]


_VARIATION_ANGLES = [
    "Rewrite this slide PUNCHIER and more confident: sharper claim title, tighter copy, "
    "stronger verbs. Keep the same archetype and facts.",
    "Make this slide MORE VISUAL: if the content suits a chart, diagram, timeline, kpi or "
    "comparison, convert it to that archetype with well-formed data; otherwise restructure "
    "the layout for stronger hierarchy.",
    "Take a DIFFERENT ANGLE on the same idea: lead with the most surprising fact or the "
    "audience's pain, reframe the title, reorder the points. Same archetype family, same facts.",
]


def slide_variations(slide: SlideIR, title: str, audience: str = "general") -> list[SlideIR]:
    """Three alternative takes on one slide, generated in parallel (3 LLM calls).
    The user picks one; rejects cost nothing further."""
    out: list[SlideIR | None] = [None] * len(_VARIATION_ANGLES)
    with ThreadPoolExecutor(max_workers=3) as ex:
        futs = {ex.submit(edit_slide, slide, ang, title, audience): i
                for i, ang in enumerate(_VARIATION_ANGLES)}
        for f in as_completed(futs):
            i = futs[f]
            try:
                sl, ch, _m = f.result()
                out[i] = sl if ch else None
            except Exception:  # noqa: BLE001
                out[i] = None
    return [s for s in out if s is not None]


# ---------------------------------------------------------------------------
# Deck chat copilot — ONE cheap LLM call parses a free-text command into an
# ordered op list; ops are applied over the existing edit infrastructure
# (structural ops are free; only rewrite/restyle/insert spend writer calls).
# ---------------------------------------------------------------------------
_COPILOT_SYS = (
    "You are a presentation-editing copilot. Given a deck OUTLINE (slide index, "
    "archetype, title) and ONE user command, output ONLY JSON: {\"ops\": [...]} — an "
    "ordered list of operations that fulfils the command. Allowed ops:\n"
    '  {"op":"move","from":int,"to":int}            — reorder a slide (0-based indices)\n'
    '  {"op":"delete","idx":int}\n'
    '  {"op":"duplicate","idx":int}\n'
    '  {"op":"insert","idx":int,"archetype":str,"title":str,"brief":str}  — new slide AT idx\n'
    '  {"op":"rewrite","idx":int,"instruction":str} — content/copy change on one slide\n'
    '  {"op":"restyle","scope":"all"|int,"instruction":str} — visual/design change\n'
    '  {"op":"retheme","theme_key":str}             — only if the user names a theme\n'
    '  {"op":"retitle","title":str}                 — change the DECK title\n'
    "Rules: use the FEWEST ops that do the job; indices refer to the outline AS GIVEN "
    "(apply order matters — account for earlier ops shifting indices); archetypes must be "
    "one of the listed ones. When the command IS actionable, emit the ops that perform it "
    "now — never reply with prose, a promise to act, or an empty list. Only return "
    "{\"ops\": []} when the command is genuinely unclear or out of scope.")


def copilot_ops(deck: DeckIR, command: str) -> list[dict]:
    outline = "\n".join(
        f"{i}: [{s.archetype}] {(s.content.get('title') or s.content.get('value') or s.content.get('quote') or '')[:70]}"
        for i, s in enumerate(deck.slides))
    archs = "/".join(ARCH_SHAPE.keys())
    user = (f'Deck: "{deck.title}"  (archetypes available: {archs})\n'
            f"OUTLINE:\n{outline}\n\nCOMMAND:\n\"\"\"\n{command.strip()}\n\"\"\"")
    text = orchestrator._call_llm(orchestrator.provider(), _COPILOT_SYS, user)
    data = orchestrator._extract_json(text) or {}
    ops = data.get("ops", [])
    return [o for o in ops if isinstance(o, dict) and o.get("op")][:12]


def apply_copilot_ops(deck: DeckIR, ops: list[dict], audience: str = "general"
                      ) -> tuple[DeckIR, list[str]]:
    """Apply a parsed op list. Returns (new_deck, human-readable log)."""
    d = deck.model_copy(deep=True)
    log: list[str] = []
    ctx = {"title": d.title, "audience": audience, "d": _detail("medium"), "detail": "medium"}
    for o in ops:
        try:
            op = o.get("op")
            n = len(d.slides)
            if op == "move":
                f, t = int(o["from"]), max(0, min(n - 1, int(o["to"])))
                if 0 <= f < n:
                    s = d.slides.pop(f); d.slides.insert(t, s)
                    log.append(f"moved slide {f + 1} → position {t + 1}")
            elif op == "delete":
                i = int(o["idx"])
                if 0 <= i < n and n > 1:
                    d.slides.pop(i); log.append(f"deleted slide {i + 1}")
            elif op == "duplicate":
                i = int(o["idx"])
                if 0 <= i < n:
                    d.slides.insert(i + 1, d.slides[i].model_copy(deep=True))
                    log.append(f"duplicated slide {i + 1}")
            elif op == "insert":
                i = max(0, min(n, int(o.get("idx", n))))
                arch = o.get("archetype") if o.get("archetype") in ARCH_SHAPE else "split"
                ps = {"archetype": arch, "title": o.get("title", "New slide"),
                      "brief": o.get("brief", ""), "points": [o.get("brief", "")]}
                sl = _write_slide(ps, ctx) or _fallback_slide(ps)
                d.slides.insert(i, sl)
                log.append(f"inserted a {arch} slide at position {i + 1}")
            elif op == "rewrite":
                i = int(o["idx"])
                if 0 <= i < n:
                    sl, ch, _m = edit_slide(d.slides[i], o.get("instruction", ""), d.title, audience)
                    if ch:
                        d.slides[i] = sl; log.append(f"rewrote slide {i + 1}")
            elif op == "restyle":
                scope = o.get("scope", "all")
                idxs = list(range(len(d.slides))) if scope == "all" else [int(scope)]
                results = edit_slides([d.slides[i] for i in idxs if 0 <= i < len(d.slides)],
                                      o.get("instruction", ""), d.title, audience)
                changed = 0
                for j, (sl, ch, _m) in zip(idxs, results):
                    if ch:
                        d.slides[j] = sl; changed += 1
                if changed:
                    log.append(f"restyled {changed} slide{'s' if changed > 1 else ''}")
            elif op == "retheme":
                from deckforge import list_themes
                tk = str(o.get("theme_key", ""))
                if tk in list_themes():
                    d.theme_key = tk; d.brand = None; log.append(f"theme → {tk}")
            elif op == "retitle":
                d.title = _san(str(o.get("title", d.title)))[:120]
                log.append("renamed the deck")
        except Exception:  # noqa: BLE001
            continue
    return d, log


def _references_slide(sources: list[dict]) -> SlideIR | None:
    """A clean 'Sources' slide listing the research citations."""
    from urllib.parse import urlparse
    items = []
    for i, s in enumerate(sources[:8], 1):
        url = s.get("url", "")
        dom = (urlparse(url).hostname or url) if url else ""
        title = (s.get("title") or dom or f"Source {i}").strip()
        items.append(_san(f"[{i}] {title} — {dom}"[:110]))
    if not items:
        return None
    return SlideIR(archetype="agenda", content={"kicker": "References", "title": "Sources", "items": items})


def plan_deck(prompt: str, audience: str, detail: str = "medium", slides: int = 0,
              research: dict | None = None) -> dict | None:
    """JUST the architect step — the outline (title/subtitle + per-slide
    archetype/title/brief/points). Exposed so the user can review & edit the
    outline BEFORE any writer tokens are spent (outline-first generation)."""
    if not orchestrator.has_llm():
        return None
    brief = (research or {}).get("brief", "") if research else ""
    sources = (research or {}).get("sources", []) if research else []
    plan = _architect(prompt, audience, detail, slides, brief=brief, sources=sources)
    if not plan or not isinstance(plan.get("slides"), list) or not plan["slides"]:
        return None
    plan["slides"] = [s for s in plan["slides"]
                      if isinstance(s, dict) and s.get("archetype") in ARCH_SHAPE]
    return plan if plan["slides"] else None


def generate_deck_multiagent(prompt: str, theme_key: str, audience: str,
                             detail: str = "medium", slides: int = 0,
                             research: dict | None = None,
                             plan: dict | None = None,
                             progress=None) -> DeckIR | None:
    """`plan` (an approved/edited outline from plan_deck) skips the architect.
    `progress(event, data)` — optional callback for streaming UIs:
    ("stage", str) · ("slide_done", {"i": int, "total": int, "title": str})."""
    if not orchestrator.has_llm():
        return None
    notify = progress or (lambda ev, data: None)
    sources = (research or {}).get("sources", []) if research else []
    if plan is None:
        notify("stage", "Planning the narrative…")
        plan = plan_deck(prompt, audience, detail, slides, research)
    if not plan or not isinstance(plan.get("slides"), list) or not plan["slides"]:
        return None
    plan_slides = [s for s in plan["slides"] if isinstance(s, dict) and s.get("archetype") in ARCH_SHAPE]
    if not plan_slides:
        return None
    ctx = {"title": plan.get("title", "") or prompt[:60], "audience": audience,
           "d": _detail(detail), "detail": detail}

    notify("stage", f"Writing {len(plan_slides)} slides…")
    written: list[SlideIR | None] = [None] * len(plan_slides)
    done = 0
    with ThreadPoolExecutor(max_workers=6) as ex:
        futs = {ex.submit(_write_slide, ps, ctx): i for i, ps in enumerate(plan_slides)}
        for f in as_completed(futs):
            i = futs[f]
            try:
                written[i] = f.result()
            except Exception:  # noqa: BLE001
                written[i] = None
            done += 1
            notify("slide_done", {"i": i, "done": done, "total": len(plan_slides),
                                  "title": (plan_slides[i].get("title") or "")[:60]})

    slides = [w if w is not None else _fallback_slide(ps)
              for ps, w in zip(plan_slides, written)]
    global last_fallback_count            # transparency: how many slides degraded
    last_fallback_count = sum(1 for w in written if w is None)

    ir_slides = [SlideIR(archetype=s.archetype, content=_sanitize(s.content), notes=s.notes)
                 for s in slides]
    # append a References slide before the closing CTA when we have cited sources
    if sources:
        ref = _references_slide(sources)
        if ref:
            if ir_slides and ir_slides[-1].archetype == "cta":
                ir_slides.insert(len(ir_slides) - 1, ref)
            else:
                ir_slides.append(ref)
    deck = DeckIR(
        title=_san(plan.get("title") or prompt[:60]),
        subtitle=_san(plan.get("subtitle", "")),
        author=_san(plan.get("author", "DeckForge")),
        theme_key=theme_key,
        slides=ir_slides,
        sources=[{"title": s.get("title", ""), "url": s.get("url", "")} for s in (sources or [])],
    )
    deck, _ = auto_repair(deck)
    if validate_deck_structure(deck) or not deck.slides:
        return None
    return deck
