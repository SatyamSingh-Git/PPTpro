"""
Phase 3 — Import / round-trip (existing decks & documents → IR).

Once anything is in the IR it becomes a first-class deck: restyle, rebrand,
retarget, export editable. Three entry points:

  pptx_to_ir(path)      — read a .pptx (python-pptx) → IR (deterministic mapping;
                          structure preserved so you can immediately restyle/export)
  text_to_ir(text,title)— a long document / pasted text → a structured deck
                          (LLM when available, deterministic chunking otherwise)
  url_to_ir(url)        — fetch a public page (SSRF-guarded) → text_to_ir

Untrusted input is treated as DATA, never instructions: PPTX is parsed with a
library (no macro execution), URLs go through the same SSRF guard as brand
ingestion, and imported text is only ever passed to the model as content.
"""
from __future__ import annotations

import re

import orchestrator
from branding import _fetch  # SSRF-guarded fetch
from critics import auto_repair
from ir import DeckIR, SlideIR, validate_deck_structure


# ---- PPTX → IR -------------------------------------------------------------
def extract_pptx(path: str) -> list[dict]:
    """Pull title / bullets / tables from each slide (no rendering, no macros)."""
    from pptx import Presentation

    prs = Presentation(path)
    out = []
    for sl in prs.slides:
        title, bullets, tables = "", [], []
        try:
            title_shape = sl.shapes.title
        except (ValueError, AttributeError):
            title_shape = None
        for sh in sl.shapes:
            if sh.has_table:
                tables.append([[c.text.strip() for c in row.cells] for row in sh.table.rows])
            elif sh.has_text_frame and sh.text_frame.text.strip():
                txt = sh.text_frame.text.strip()
                if title_shape is not None and sh == title_shape and not title:
                    title = txt.replace("\n", " ").strip()
                else:
                    bullets.extend(ln.strip() for ln in txt.split("\n") if ln.strip())
        out.append({"title": title, "bullets": bullets, "tables": tables})
    return out


_NUM_RE = re.compile(r"(\$|₹|€|£)?\s*\d[\d,\.]*\s*(%|k|m|bn|b|x|×|\+)?", re.I)
_DATE_RE = re.compile(r"\b(19|20)\d{2}\b|\bQ[1-4]\b|\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)"
                      r"|\b(day|week|month|year|phase|stage)\s*\d", re.I)
_STEP_RE = re.compile(r"^\s*(step\s*\d|phase\s*\d|stage\s*\d|\d+[\).\:]|first|second|third|then|finally)\b", re.I)


def _looks_metric(b: str) -> bool:
    """A short 'value + label' bullet like '42% growth' or '$1.2M ARR'."""
    b = b.strip()
    if len(b) > 36 or not _NUM_RE.search(b):
        return False
    m = _NUM_RE.search(b)
    return bool(m and (m.group(2) or (m.group(1)) or "%" in b))


def _kv_split(b: str) -> tuple[str, str]:
    """Split 'Revenue: $1.2M' / '$1.2M revenue' into (value, label)."""
    b = b.strip()
    if ":" in b:
        a, c = b.split(":", 1)
        return c.strip(), a.strip()
    m = _NUM_RE.search(b)
    if m:
        val = m.group(0).strip()
        label = (b[:m.start()] + b[m.end():]).strip(" -–—:")
        return val, label or b
    return b, ""


def _map_slide(i: int, s: dict) -> SlideIR:
    title = s["title"] or (s["bullets"][0] if s["bullets"] else f"Slide {i + 1}")
    bullets = s["bullets"]
    if i == 0:
        return SlideIR(archetype="cover", content={
            "title": title, "subtitle": (bullets[0] if bullets else "")})
    if s["tables"]:
        tbl = s["tables"][0]
        cols = tbl[0] if tbl else ["", ""]
        rows = list(tbl[1:]) if len(tbl) > 1 else []
        return SlideIR(archetype="comparison", content={
            "title": title, "columns": cols, "highlight": 1, "rows": rows or [cols]})
    body = bullets[1:] if (title == (bullets[0] if bullets else None)) else bullets
    # KPI: 2-4 bullets that are mostly metrics
    metrics = [b for b in body if _looks_metric(b)]
    if 2 <= len(metrics) <= 4 and len(metrics) >= len(body) - 1:
        items = []
        for b in metrics[:4]:
            val, label = _kv_split(b)
            items.append({"value": val[:12], "label": label[:40] or "Metric"})
        return SlideIR(archetype="kpi", content={"title": title, "items": items})
    # Timeline: most bullets carry a date/phase marker
    if body and sum(1 for b in body if _DATE_RE.search(b)) >= max(2, len(body) - 1):
        events = []
        for b in body[:5]:
            m = _DATE_RE.search(b)
            date = m.group(0) if m else ""
            label = b.replace(date, "").strip(" -–—:") or b
            events.append({"date": date[:10], "title": label[:48], "body": ""})
        return SlideIR(archetype="timeline", content={"title": title, "events": events})
    # Process: bullets that read as ordered steps
    if 2 <= len(body) <= 5 and sum(1 for b in body if _STEP_RE.match(b)) >= max(2, len(body) - 1):
        steps = [{"title": _STEP_RE.sub("", b).strip(" -–—:.")[:40] or f"Step {j+1}",
                  "body": ""} for j, b in enumerate(body[:5])]
        return SlideIR(archetype="process", content={"title": title, "steps": steps})
    # Bento: 3-6 short parallel points → tiles with icons (richer than a plain list)
    if 3 <= len(body) <= 6 and all(len(b) <= 70 for b in body):
        return SlideIR(archetype="bento", content={
            "title": title, "tiles": [{"icon": "check", "title": b[:40],
                                       "body": ""} for b in body]})
    if len(body) >= 3:
        return SlideIR(archetype="agenda", content={"title": title, "items": body[:6]})
    if body:
        return SlideIR(archetype="split", content={
            "title": title, "body": body,
            "visual": {"kind": "stack", "items": [
                {"icon": "check", "title": b[:28], "sub": "", "tag": ""} for b in body[:3]]}})
    return SlideIR(archetype="section", content={"num": f"{i:02d}", "title": title})


def pptx_to_ir(path: str, deck_title: str = "Imported deck", restructure: bool = False) -> DeckIR:
    raw = extract_pptx(path)
    if restructure and orchestrator.has_llm():
        ai = _restructure_ai(raw, deck_title)
        if ai:
            return ai
    slides = [_map_slide(i, s) for i, s in enumerate(raw)]
    deck = DeckIR(title=deck_title, theme_key="slate", slides=slides)
    deck, _ = auto_repair(deck)
    return deck


def _restructure_ai(raw: list[dict], deck_title: str) -> DeckIR | None:
    """Optional: hand the extracted slide skeletons to the model so it can map
    them onto our richer archetypes (kpi/chart/diagram/timeline/…) while keeping
    the original facts and slide order. Falls back to deterministic on any issue."""
    lines = []
    for i, s in enumerate(raw):
        lines.append(f"--- Slide {i + 1} ---")
        if s["title"]:
            lines.append(f"Title: {s['title']}")
        for b in s["bullets"]:
            lines.append(f"- {b}")
        for tbl in s["tables"]:
            lines.append("Table: " + " | ".join(tbl[0]) if tbl else "Table")
    blob = "\n".join(lines)[:12000]
    return text_to_ir(f"(Existing deck to re-design, KEEP the slide order and every fact)\n{blob}", deck_title)


# ---- text / URL → IR -------------------------------------------------------
def html_to_text(html: str) -> str:
    html = re.sub(r"(?is)<(script|style|nav|footer|header)[^>]*>.*?</\1>", " ", html)
    html = re.sub(r"(?is)<br\s*/?>", "\n", html)
    html = re.sub(r"(?is)</(p|div|li|h[1-6])>", "\n", html)
    text = re.sub(r"(?s)<[^>]+>", " ", html)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    return text.strip()


def url_to_ir(url: str) -> DeckIR:
    text = html_to_text(_fetch(url))
    title = ""
    m = re.search(r"(?is)<title[^>]*>([^<]+)</title>", _fetch(url))
    if m:
        title = re.split(r"[|\-–—:]", m.group(1))[0].strip()
    return text_to_ir(text[:12000], title or "Imported page")


def text_to_ir(text: str, title: str = "Imported deck") -> DeckIR:
    text = (text or "").strip()
    if not text:
        return DeckIR(title=title, theme_key="slate",
                      slides=[SlideIR(archetype="cover", content={"title": title})])
    if orchestrator.has_llm():
        deck = _text_to_ir_llm(text, title)
        if deck:
            return deck
    return _text_to_ir_deterministic(text, title)


def _text_to_ir_llm(text: str, title: str) -> DeckIR | None:
    from ir import ARCHETYPE_INFO
    from deckforge import list_themes

    guide = (orchestrator._IR_GUIDE
             .replace("THEMES", "/".join(list_themes()))
             .replace("ARCHETYPES", "/".join(ARCHETYPE_INFO.keys())))
    user = (f"Turn the SOURCE CONTENT below into a tight, well-structured deck. "
            f"Preserve the key facts and wording; do NOT invent statistics. "
            f"Suggested title: {title}.\n\nSOURCE CONTENT:\n\"\"\"\n{text}\n\"\"\"\n\n{guide}")
    try:
        out = orchestrator._call_llm(orchestrator.provider(), orchestrator._SYSTEM, user)
        data = orchestrator._extract_json(out)
    except Exception:  # noqa: BLE001
        return None
    if not data or not isinstance(data.get("slides"), list):
        return None
    data.setdefault("theme_key", "slate")
    data.setdefault("title", title)
    slides = []
    for s in data["slides"]:
        try:
            slides.append(SlideIR(**s))
        except Exception:  # noqa: BLE001
            continue
    data["slides"] = [s.model_dump() for s in slides]
    try:
        deck = DeckIR(**data)
    except Exception:  # noqa: BLE001
        return None
    deck, _ = auto_repair(deck)
    return deck if not validate_deck_structure(deck) and deck.slides else None


def _text_to_ir_deterministic(text: str, title: str) -> DeckIR:
    """No-LLM fallback: split into paragraphs/headings → cover + content slides."""
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if len(p.strip()) > 30]
    slides = [SlideIR(archetype="cover", content={
        "title": title, "subtitle": paras[0][:120] if paras else ""})]
    for i, p in enumerate(paras[1:13], 1):
        sentences = re.split(r"(?<=[.!?])\s+", p)
        head = sentences[0][:60] if sentences else f"Point {i}"
        pts = [s.strip() for s in sentences[1:5] if s.strip()] or [p[:160]]
        slides.append(SlideIR(archetype="split", content={
            "kicker": f"{i:02d}", "title": head, "body": pts,
            "visual": {"kind": "stack", "items": [
                {"icon": "check", "title": (s[:26] or "Note"), "sub": "", "tag": ""}
                for s in pts[:3]]}}))
    slides.append(SlideIR(archetype="cta", content={
        "title": "Summary", "subtitle": "Imported with DeckForge — restyle and export."}))
    deck = DeckIR(title=title, theme_key="slate", slides=slides)
    deck, _ = auto_repair(deck)
    return deck
