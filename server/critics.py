"""
Phase 4 — the quality loop: critic panel + scoring + auto-repair.

This is where "luckily good" becomes "consistently good" (BUILD_PLAN Part B4).
Two halves:

  * critique(deck)  — five critics (narrative / design / data / density / a11y)
    score the deck and return concrete, located findings. Pure, deterministic,
    no LLM, no network — safe to run on every keystroke or in CI.
  * auto_repair(deck) — the fixes critics can apply mechanically (normalize chart
    number formats, coerce chart values to numbers, clamp bento spans, square up
    comparison rows). Returns a repaired deck + a list of what changed.

The LLM-assisted "action-title" rewrite lives in orchestrator (needs a provider);
everything here works offline so the tool always has a quality signal.
"""
from __future__ import annotations

import re
from typing import Any

from branding import build_theme
from deckforge.theme import contrast_ratio
from ir import DeckIR

SEVERITY_WEIGHT = {"error": 18, "warn": 7, "info": 2}
DIMENSIONS = ["narrative", "design", "data", "density", "accessibility", "factual", "fit"]

# density caps (mirror the engine's, but structured)
_HEAVY = {"table", "comparison", "bento", "agenda", "pricing", "process",
          "split", "kpi", "chart", "diagram", "dashboard", "gantt"}
_META_KEYS = {"caption", "footer", "attribution", "source", "period", "cta", "num"}
_DISPLAY_KEYS = {"title", "quote"}
_CONTENT_ARCHES = {"kpi", "bento", "chart", "comparison", "split", "process",
                   "dashboard", "table"}


def _finding(dim: str, severity: str, message: str, slide: int | None = None,
             fixable: bool = False) -> dict:
    return {"dim": dim, "severity": severity, "message": message,
            "slide": slide, "fixable": fixable}


def _walk_strings(content: dict[str, Any]):
    def walk(key, val):
        if isinstance(val, str):
            yield key, val
        elif isinstance(val, dict):
            for k, v in val.items():
                yield from walk(k, v)
        elif isinstance(val, (list, tuple)):
            for v in val:
                yield from walk(key, v)
    for k, v in content.items():
        yield from walk(k, v)


def _is_number(x: Any) -> bool:
    if isinstance(x, (int, float)):
        return True
    if isinstance(x, str):
        try:
            float(x.replace(",", "").strip())
            return True
        except ValueError:
            return False
    return False


# ---------------------------------------------------------------------------
# chart fmt normalization (shared by data-critic and auto-repair)
# ---------------------------------------------------------------------------
def normalize_fmt(fmt: Any) -> str:
    """Turn a loose fmt ("0", "₹%v Cr", "%v%", "{}") into a valid Python format
    string with a real placeholder. Falls back to a plain grouped integer."""
    default = "{:,.0f}"
    if not fmt or not isinstance(fmt, str):
        return default
    f = fmt.strip()
    if f in ("0", "{}", "{:.0f}", "{:,.0f}"):
        return default
    # already a valid python format with a placeholder?
    if "{" in f and "}" in f:
        try:
            f.format(123.0)
            return f
        except (ValueError, KeyError, IndexError):
            pass
    # a "%v"-style template (e.g. "₹%v Cr", "$%v", "%v%")
    for token in ("%v", "%V", "{v}", "{value}"):
        if token in f:
            pre, post = f.split(token, 1)
            return f"{pre}{{:,.0f}}{post}"
    return default


def _coerce_num(x: Any) -> float:
    if isinstance(x, (int, float)):
        return float(x)
    if isinstance(x, str):
        m = re.search(r"-?\d[\d,]*\.?\d*", x)
        if m:
            return float(m.group(0).replace(",", ""))
    return 0.0


# ---------------------------------------------------------------------------
# critics
# ---------------------------------------------------------------------------
def _critic_accessibility(deck: DeckIR, theme) -> list[dict]:
    out, pal = [], theme.palette
    for where, bg in (("background", pal.bg), ("surface", pal.surface)):
        cr = contrast_ratio(pal.text, bg)
        if cr < theme.min_contrast:
            out.append(_finding("accessibility", "error",
                f"Body text on {where} is {cr}:1 (needs ≥ {theme.min_contrast}:1 for WCAG AA)."))
    if contrast_ratio(pal.primary, pal.bg) < 3.0:
        out.append(_finding("accessibility", "warn",
            f"Accent on background is {contrast_ratio(pal.primary, pal.bg)}:1 (aim ≥ 3:1)."))
    return out


def _critic_density(deck: DeckIR, theme) -> list[dict]:
    out = []
    for i, sl in enumerate(deck.slides):
        words = 0
        for key, txt in _walk_strings(sl.content):
            if key in _META_KEYS:
                continue
            words += len(txt.split())
            if key in _DISPLAY_KEYS:
                longest = max((len(line) for line in txt.split("\n")), default=0)
                if longest > 64:
                    out.append(_finding("density", "warn",
                        f"{key.capitalize()} runs ~{longest} chars on one line — may overflow.", i))
            for tok in txt.split():
                if len(tok) > 28:
                    out.append(_finding("density", "error",
                        f"Unbreakable token '{tok[:22]}…' will overflow its box.", i))
        cap = theme.max_words * (3 if sl.archetype in _HEAVY else 1)
        if words > cap:
            out.append(_finding("density", "warn",
                f"~{words} words (> {cap}) — tighten to one idea per slide.", i))
    return out


def _critic_data(deck: DeckIR, theme) -> list[dict]:
    out = []
    for i, sl in enumerate(deck.slides):
        c = sl.content
        if sl.archetype == "chart":
            kind = c.get("chart")
            if kind == "bar":
                cats, vals = c.get("cats", []), c.get("values", [])
                if len(cats) != len(vals):
                    out.append(_finding("data", "error",
                        f"Chart has {len(cats)} categories but {len(vals)} values.", i, True))
                if any(not isinstance(v, (int, float)) for v in vals):
                    out.append(_finding("data", "error",
                        "Chart values are stored as text — they won't plot until converted to numbers.", i, True))
                if c.get("fmt") and str(normalize_fmt(c.get("fmt"))) != str(c.get("fmt")):
                    out.append(_finding("data", "warn",
                        f"Chart number format '{c.get('fmt')}' is non-standard — values may not show.", i, True))
            elif kind == "line":
                if len(c.get("labels", [])) != len(c.get("values", [])):
                    out.append(_finding("data", "error", "Line chart labels/values length mismatch.", i, True))
                if any(not isinstance(v, (int, float)) for v in c.get("values", [])):
                    out.append(_finding("data", "error", "Line chart values are stored as text — convert to numbers.", i, True))
        if sl.archetype == "comparison":
            cols = c.get("columns", [])
            for r in c.get("rows", []):
                if isinstance(r, list) and len(r) != len(cols):
                    out.append(_finding("data", "warn",
                        "A comparison row's cell count doesn't match the columns.", i, True))
                    break
        # uncited numbers in a stat/kpi without a caption/source
        if sl.archetype in ("stat", "kpi") and not c.get("caption") and not c.get("bind"):
            out.append(_finding("data", "info",
                "Headline number has no source/caption — add provenance for trust.", i))
    # cross-slide consistency: the same KPI label shouldn't disagree
    seen: dict[str, tuple[str, int]] = {}
    for i, sl in enumerate(deck.slides):
        if sl.archetype != "kpi":
            continue
        for it in sl.content.get("items", []):
            lbl = str(it.get("label", "")).strip().lower()
            val = str(it.get("value", "")).strip()
            if not lbl or not val:
                continue
            if lbl in seen and seen[lbl][0] != val:
                out.append(_finding("data", "warn",
                    f"'{it.get('label')}' is {val} here but {seen[lbl][0]} on slide "
                    f"{seen[lbl][1] + 1} — make metrics consistent.", i))
            else:
                seen[lbl] = (val, i)
    return out


def _sat_lum(hexv: str) -> tuple[float, float]:
    """(saturation, lightness) of a hex colour, 0..1 — for harmony checks."""
    import colorsys
    from deckforge.theme import hex_to_rgb
    try:
        r, g, b = hex_to_rgb(hexv)
    except Exception:  # noqa: BLE001
        return 0.0, 0.5
    _, light, sat = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
    return sat, light


_DESIGN_COLOR_KEYS = ("accent", "accent2", "heading_color", "text_color", "bg_color", "surface_color")


def _critic_design(deck: DeckIR, theme) -> list[dict]:
    """The design-director: a real taste gate (PLAYBOOK §3 colour discipline, §9
    contrast) over the per-slide design overrides, plus the bento sanity checks."""
    out = []
    pal = theme.palette
    theme_sat = max(_sat_lum(pal.primary)[0], _sat_lum(pal.secondary)[0])
    custom_accents: set[str] = set()
    for i, sl in enumerate(deck.slides):
        d = getattr(sl, "design", None) or {}
        if isinstance(d, dict):
            bg = d.get("bg_color") if str(d.get("bg_color", "")).startswith("#") else pal.bg
            for acc in (d.get("accent"), d.get("accent2")):
                if isinstance(acc, str) and acc.startswith("#"):
                    custom_accents.add(acc.upper())
                    s, _l = _sat_lum(acc)
                    if theme_sat < 0.45 and (s - theme_sat) > 0.45:
                        out.append(_finding("design", "warn",
                            f"Accent {acc} is far more saturated than this restrained theme — "
                            f"it reads as a clash; keep accents in the theme's colour family.", i))
            for key in ("heading_color", "text_color"):
                c = d.get(key)
                if isinstance(c, str) and c.startswith("#"):
                    cr = contrast_ratio(c, bg)
                    if cr < 4.5:
                        out.append(_finding("design", "warn",
                            f"Custom {key.replace('_', ' ')} {c} is only {cr}:1 on its background "
                            f"(needs >= 4.5:1) — hard to read.", i))
        # bento sanity
        if sl.archetype == "bento":
            for t in sl.content.get("tiles", []):
                span = t.get("span")
                if span is not None and (not isinstance(span, int) or span < 1 or span > 6):
                    out.append(_finding("design", "warn",
                        f"Bento tile span={span} is out of range (1–6) — tile will render wrong.", i, True))
                    break
            n = len(sl.content.get("tiles", []))
            if n and (n < 2 or n > 6):
                out.append(_finding("design", "info", f"{n} bento tiles — 3–6 reads best.", i))
    # deck-level colour discipline (PLAYBOOK §3: <= ~3 colours doing real work)
    if len(custom_accents) > 3:
        out.append(_finding("design", "info",
            f"{len(custom_accents)} different accent colours across the deck — limit to 2–3 for a "
            f"cohesive, designed feel (let the theme carry the palette)."))
    return out


# ---------------------------------------------------------------------------
# fact-check critic (deterministic, free) — flags SPECIFIC figures with no cited
# source. Pairs with Research (deck.sources) + bound data to make decks defensible.
# ---------------------------------------------------------------------------
_NUM_TOKEN = re.compile(r"(?<![\w.])(\d[\d,]*\.?\d*)\s*%?")


def _is_specific_number(tok: str) -> bool:
    """A precise (non-illustrative) figure: decimal, thousands-separated, or a 3+
    digit non-round, non-year integer. Round numbers (10, 50%, 1000, 3) are fine."""
    raw = tok.replace(",", "")
    if "." in raw and any(ch.isdigit() for ch in raw.split(".")[-1]):
        return True
    if "," in tok:
        return True
    if not raw.isdigit():
        return False
    if len(raw) <= 2:
        return False
    if len(raw) == 4 and 1900 <= int(raw) <= 2099:        # a year, not a stat
        return False
    return not raw.endswith("0")                          # 347/1247 specific; 100/250 round


def _slide_has_provenance(content: dict) -> bool:
    cap = " ".join(str(content.get(k, "")) for k in ("caption", "source", "footer")).lower()
    if content.get("bind"):
        return True
    return bool(cap.strip()) and ("source" in cap or "[" in cap or "http" in cap
                                  or len(cap.strip()) > 8)


def _critic_factual(deck: DeckIR, theme) -> list[dict]:
    out = []
    has_sources = bool(getattr(deck, "sources", None))
    deck_specific = 0
    for i, sl in enumerate(deck.slides):
        if sl.archetype in ("cover", "section", "quote", "cta", "agenda"):
            continue
        if _slide_has_provenance(sl.content):
            continue
        found = None
        for key, txt in _walk_strings(sl.content):
            if key in _META_KEYS:
                continue
            for m in _NUM_TOKEN.finditer(txt):
                if _is_specific_number(m.group(1)):
                    found = m.group(0).strip()
                    break
            if found:
                break
        if found:
            deck_specific += 1
            tip = "tie it to a source" if has_sources else "add a caption with the source, or regenerate with Research on"
            out.append(_finding("factual", "info",
                f"Specific figure '{found}' has no cited source — {tip}.", i))
    if not has_sources and deck_specific >= 3:
        out.append(_finding("factual", "warn",
            f"{deck_specific} slides state precise figures but the deck cites no sources — "
            f"turn on Research (or add source captions) to make the numbers defensible."))
    return out


def _critic_narrative(deck: DeckIR, theme) -> list[dict]:
    out = []
    arches = [s.archetype for s in deck.slides]
    if not arches or arches[0] != "cover":
        out.append(_finding("narrative", "warn", "Deck doesn't open with a cover slide."))
    if "cta" not in arches:
        out.append(_finding("narrative", "info", "No closing call-to-action slide."))
    if len(deck.slides) > 8 and "section" not in arches:
        out.append(_finding("narrative", "info",
            "Long deck with no section dividers — group it into parts."))
    for i, sl in enumerate(deck.slides):
        if sl.archetype in _CONTENT_ARCHES:
            title = (sl.content.get("title") or "").strip()
            words = title.split()
            if title and len(words) <= 2:
                out.append(_finding("narrative", "info",
                    f"Title '{title}' is a topic, not a claim — state the takeaway.", i, True))
    return out


# ---------------------------------------------------------------------------
# fit critic (deterministic) — flags LAYOUT overflow the word-count critics miss:
# too many cards/columns for the format. The renderer already shrinks content to
# fit (it no longer clips), so this only fires when even shrunk content is genuinely
# cramped. Findings are NOT mechanically auto-repaired (capping items = silent data
# loss); they're fixable via the per-slide Fix button, which consolidates with AI
# (user keeps/undoes). This is why Review can show 100 yet a slide still overflowed —
# it had no fit check at all.
# ---------------------------------------------------------------------------
def _critic_fit(deck: DeckIR, theme) -> list[dict]:
    out = []
    try:
        from deckforge.formats import dims as _dims
        W, H = _dims(getattr(deck, "format", "wide") or "wide")
    except Exception:  # noqa: BLE001
        W, H = 1280, 720
    narrow = (W / H) <= 1.1 if H else False        # square / story stack vertically
    kpi_max  = 5 if narrow else 6                   # beyond this, even shrunk = cramped
    price_max = 4
    cmp_max  = 4 if narrow else 6
    tbl_max  = 5 if narrow else 8
    dash_max = 8
    for i, sl in enumerate(deck.slides):
        c, a = sl.content, sl.archetype
        if a == "kpi":
            items = c.get("items", []) or []
            n = len(items)
            if n > kpi_max:
                out.append(_finding("fit", "warn",
                    f"{n} KPI cards is too many for this format — even shrunk they get cramped; keep "
                    f"~4 and move the rest to a second metrics slide.", i))
            elif n >= 5:
                out.append(_finding("fit", "info",
                    f"{n} KPI cards is on the busy side — 3-4 reads cleanest.", i))
            for it in items:
                v = str(it.get("value", ""))
                if len(v) > 12:
                    out.append(_finding("fit", "info",
                        f"KPI value '{v[:18]}...' is long — abbreviate (e.g. 'Rs 4.2L Cr') so it stays "
                        f"large and legible.", i))
                    break
        elif a == "pricing" and len(c.get("plans", []) or []) > price_max:
            out.append(_finding("fit", "warn",
                f"{len(c.get('plans'))} pricing columns get narrow — keep <= {price_max} or split.", i))
        elif a == "comparison" and len(c.get("columns", []) or []) > cmp_max:
            out.append(_finding("fit", "warn",
                f"{len(c.get('columns'))} comparison columns will clip on this format — keep "
                f"<= {cmp_max} or split the table.", i))
        elif a == "table" and len(c.get("columns", []) or []) > tbl_max:
            out.append(_finding("fit", "warn",
                f"{len(c.get('columns'))} table columns are too many for this format — keep "
                f"<= {tbl_max} or split.", i))
        elif a == "dashboard" and len(c.get("tiles", []) or []) > dash_max:
            out.append(_finding("fit", "warn",
                f"{len(c.get('tiles'))} dashboard tiles will be cramped — keep <= {dash_max} or "
                f"use a second dashboard.", i))
    return out


def critique(deck: DeckIR) -> dict:
    """Run all critics; return scores + located findings."""
    theme = build_theme(deck)
    by_dim = {
        "narrative": _critic_narrative(deck, theme),
        "design": _critic_design(deck, theme),
        "data": _critic_data(deck, theme),
        "density": _critic_density(deck, theme),
        "accessibility": _critic_accessibility(deck, theme),
        "factual": _critic_factual(deck, theme),
        "fit": _critic_fit(deck, theme),
    }
    dims = {}
    all_findings = []
    for dim, finds in by_dim.items():
        penalty = sum(SEVERITY_WEIGHT[f["severity"]] for f in finds)
        dims[dim] = {"score": max(0, 100 - penalty), "findings": finds}
        all_findings.extend(finds)

    overall = round(sum(d["score"] for d in dims.values()) / len(dims))

    # per-slide scores
    slide_scores = []
    for i in range(len(deck.slides)):
        pen = sum(SEVERITY_WEIGHT[f["severity"]] for f in all_findings if f["slide"] == i)
        slide_scores.append(max(0, 100 - pen))

    all_findings.sort(key=lambda f: (-SEVERITY_WEIGHT[f["severity"]], f["slide"] if f["slide"] is not None else -1))
    return {"score": overall, "dimensions": dims, "findings": all_findings,
            "slide_scores": slide_scores,
            "counts": {s: sum(1 for f in all_findings if f["severity"] == s)
                       for s in ("error", "warn", "info")}}


# ---------------------------------------------------------------------------
# fix-instruction: turn a single slide's outstanding findings into ONE concrete
# directive for the LLM slide-editor. Mechanical issues are handled by
# auto_repair; this covers the taste/copy/provenance ones a human would address.
# ---------------------------------------------------------------------------
def fix_instruction(findings: list[dict]) -> str:
    """Compose an editor instruction from the findings still on a slide AFTER
    mechanical repair. Returns '' when nothing here needs an AI rewrite."""
    want: list[str] = []

    def add(s: str) -> None:
        if s not in want:
            want.append(s)

    for f in findings:
        dim, msg = f.get("dim"), (f.get("message") or "").lower()
        if dim == "density":
            m = re.search(r">\s*(\d+)\)", f.get("message") or "")
            tgt = f" to about {m.group(1)} words" if m else ""
            add(f"Tighten this slide to ONE clear idea{tgt}: cut filler, shorten sentences, keep only "
                f"the strongest points and the key numbers, and break or rephrase any over-long line or "
                f"unbreakable word so nothing overflows its box. Keep the meaning and the archetype.")
        elif dim == "narrative" and "title" in msg:
            add("Rewrite the title as a specific takeaway claim (a full insight the audience should "
                "remember), not a one- or two-word topic label.")
        elif dim == "factual" or (dim == "data" and any(w in msg for w in ("source", "caption", "provenance"))):
            add("For any precise figure with no source, add a short caption noting where it comes from; "
                "if the number is only illustrative, round it to a clearly approximate value.")
        elif dim == "design":
            add("Fix the slide's custom colours so they fit the theme: bring any clashing accent into the "
                "theme's colour family (lower its saturation) and ensure text is at least 4.5:1 contrast "
                "on its background.")
        elif dim == "fit":
            add("This slide has more cards/columns than fit cleanly. Keep only the 3-4 most important "
                "items here and DROP or merge the weakest (do not invent new ones), and abbreviate any "
                "over-long values (e.g. 'Rs 4.2L Cr' not 'Rs 4,20,000 Cr') so they stay large and legible. "
                "Keep the same archetype.")
    return " ".join(want)


# ---------------------------------------------------------------------------
# auto-repair (deterministic)
# ---------------------------------------------------------------------------
def auto_repair(deck: DeckIR) -> tuple[DeckIR, list[str]]:
    """Apply every fix that can be made mechanically. Returns (deck, applied)."""
    applied: list[str] = []
    d = deck.model_copy(deep=True)
    for i, sl in enumerate(d.slides, 1):
        c = sl.content
        if sl.archetype == "chart":
            kind = c.get("chart")
            # normalize the number format
            if c.get("fmt") is not None:
                fixed = normalize_fmt(c.get("fmt"))
                if fixed != c.get("fmt"):
                    c["fmt"] = fixed
                    applied.append(f"slide {i}: normalized chart number format → {fixed}")
            # coerce values to numbers + align lengths
            if kind == "bar":
                _repair_xy(c, "cats", "values", i, applied)
            elif kind == "line":
                _repair_xy(c, "labels", "values", i, applied)
            else:
                _repair_chart_numbers(c, kind)
        if sl.archetype == "bento":
            for t in c.get("tiles", []):
                span = t.get("span")
                if span is not None and (not isinstance(span, int) or span < 1 or span > 6):
                    t["span"] = max(2, min(6, int(span) if isinstance(span, (int, float)) else 2)) or 2
                    applied.append(f"slide {i}: clamped a bento tile span to {t['span']}")
        if sl.archetype == "comparison":
            cols = c.get("columns", [])
            for r in c.get("rows", []):
                if isinstance(r, list) and cols and len(r) != len(cols):
                    if len(r) < len(cols):
                        r.extend([""] * (len(cols) - len(r)))
                    else:
                        del r[len(cols):]
                    applied.append(f"slide {i}: squared up a comparison row to {len(cols)} cells")
    return d, applied


def _repair_chart_numbers(c: dict, kind: str) -> None:
    """Coerce the numeric fields of the extended chart kinds to real numbers so a
    stray string ("40") from the AI can't break the (arithmetic) SVG generators."""
    def fix_series(seq, *keys):
        for s in seq or []:
            if not isinstance(s, dict):
                continue
            for k in keys:
                if k == "values":
                    s["values"] = [_coerce_num(v) for v in s.get("values", [])]
                elif k in s:
                    s[k] = _coerce_num(s[k])
    if kind in ("stacked", "stacked100", "marimekko"):
        fix_series(c.get("series"), "values")
        if kind == "marimekko":
            c["weights"] = [_coerce_num(v) for v in c.get("weights", [])]
    elif kind == "slope":
        fix_series(c.get("series"), "start", "end")
    elif kind == "combo":
        for key in ("bars", "line"):
            if isinstance(c.get(key), dict):
                c[key]["values"] = [_coerce_num(v) for v in c[key].get("values", [])]
    elif kind == "tornado":
        for key in ("left", "right"):
            if isinstance(c.get(key), dict):
                c[key]["values"] = [_coerce_num(v) for v in c[key].get("values", [])]
    elif kind == "waterfall":
        for st in c.get("steps", []):
            if isinstance(st, dict):
                st["value"] = _coerce_num(st.get("value", 0))
    elif kind in ("scatter", "bubble"):
        for pt in c.get("points", []):
            if isinstance(pt, dict):
                pt["x"] = _coerce_num(pt.get("x", 0)); pt["y"] = _coerce_num(pt.get("y", 0))
                if kind == "bubble":
                    pt["r"] = _coerce_num(pt.get("r", 1)) or 1
    elif kind == "candlestick":
        for o in c.get("ohlc", []):
            if isinstance(o, dict):
                for k in ("o", "h", "l", "c"):
                    o[k] = _coerce_num(o.get(k, 0))
    elif kind == "dumbbell":
        for it in c.get("items", []):
            if isinstance(it, dict):
                it["a"] = _coerce_num(it.get("a", 0)); it["b"] = _coerce_num(it.get("b", 0))
    elif kind == "lollipop":
        c["values"] = [_coerce_num(v) for v in c.get("values", [])]
    elif kind == "heatmap":
        c["matrix"] = [[_coerce_num(v) for v in row] for row in c.get("matrix", []) if isinstance(row, list)]


def _repair_xy(c: dict, xkey: str, ykey: str, i: int, applied: list[str]) -> None:
    xs = list(c.get(xkey, []) or [])
    ys = list(c.get(ykey, []) or [])
    if any(not isinstance(v, (int, float)) for v in ys):
        ys = [_coerce_num(v) for v in ys]
        applied.append(f"slide {i}: converted chart values to numbers")
    # labels and values MUST be the same length or the renderer indexes past the
    # end (pad short labels, trim long ones) — guards empty/missing labels too.
    if len(xs) != len(ys):
        if len(xs) < len(ys):
            xs = xs + [str(k + 1) for k in range(len(xs), len(ys))]
        else:
            xs = xs[:len(ys)]
        applied.append(f"slide {i}: aligned chart labels to {len(ys)} value(s)")
    c[xkey], c[ykey] = xs, ys
