"""
Phase 7 — IR transforms (the IR "superpowers").

Because everything is one typed Intent IR, a deck can be transformed into coherent
derivatives by rewriting the IR — never re-authoring from scratch:

  translate  — every visible string into another language (structure preserved)
  retarget   — rewrite copy for a different audience (board / sales / engineer …)
  tone       — shift the writing tone (confident / friendly / formal …)
  compress   — fewer slides / tighter copy (merge & drop, keep the argument)
  expand     — more depth (split dense slides, add detail)

Each is an LLM IR→IR function: send the deck, get back a *valid* deck. We always
auto-repair and structurally validate the result, and fall back to the original
deck if anything comes back malformed — a transform can never corrupt your deck.

Retheme/rebrand are not here: they're pure token swaps already handled by the
theme picker / brand kit (no LLM needed).
"""
from __future__ import annotations

import json

import orchestrator
from critics import auto_repair
from ir import DeckIR, validate_deck_structure

# transforms that may change the slide COUNT (not just text)
_STRUCTURAL = {"compress", "expand"}


def _text_blob(d: DeckIR) -> str:
    """All human-readable copy in a deck, concatenated — used to detect a no-op
    (e.g. the model returned the text untranslated)."""
    parts = [d.title or "", d.subtitle or ""]

    def walk(v):
        if isinstance(v, str):
            parts.append(v)
        elif isinstance(v, list):
            for x in v:
                walk(x)
        elif isinstance(v, dict):
            for x in v.values():
                walk(x)
    for s in d.slides:
        walk(s.content)
    return "\n".join(p for p in parts if p).strip()


def available() -> bool:
    return orchestrator.has_llm()


def _instruction(kind: str, opt: str) -> str:
    return {
        "translate": (
            f"Rewrite EVERY human-readable string so the deck reads in {opt}. Translate the "
            f"MEANING into {opt} — never leave a value in its original language. If {opt} names a "
            f"code-mixed or 'combination' style (e.g. 'Hinglish' / 'English+Hindi' = Hindi mixed "
            f"with English, 'Spanglish'), write natural code-mixed text in that style, using "
            f"Roman/Latin script unless a script is explicitly named. Keep numbers, dates, URLs, "
            f"code and brand/product names intact, and do NOT change the JSON structure, "
            f"archetypes, or keys — only translate the text values."),
        "retarget": (
            f"Rewrite the copy for a {opt} audience: adjust emphasis, examples, "
            f"level of detail and vocabulary for that reader. Keep the SAME slides, "
            f"archetypes and keys — only change text values."),
        "tone": (
            f"Rewrite the copy in a {opt} tone. Keep the SAME slides, archetypes "
            f"and keys — only change text values."),
        "compress": (
            f"Make this deck more concise — aim for about {opt or 'half the'} slides. "
            f"Merge related ideas, drop the weakest, tighten every line to its claim. "
            f"You MAY remove or merge slides, but every slide must keep a valid "
            f"archetype and its required keys."),
        "expand": (
            (f"Expand this deck to about {opt} slides: split dense slides into focused "
             f"ones and add supporting detail to reach roughly that many. "
             if opt else
             "Add depth: split overly dense slides into focused ones and add a little "
             "supporting detail where it strengthens the argument. ")
            + "You MAY add slides, but every slide must keep a valid archetype and its required keys."),
    }.get(kind, "")


_SYSTEM = (
    "You transform a presentation deck expressed as DeckForge Intent IR (JSON). "
    "You return ONLY the full transformed deck as a single JSON object — same shape "
    "as the input: {version,title,subtitle,author,theme_key,brand,slides:[{archetype,"
    "content,notes}]}. Never invent precise statistics. Preserve every slide's "
    "archetype and the content keys it needs. Output JSON only, no prose, no fences."
)


def transform(deck: DeckIR, kind: str, option: str = "") -> tuple[DeckIR, bool, str]:
    """Return (deck, changed, message). On any failure, returns the original deck.

    Text transforms (translate / retarget / tone) run PER SLIDE in parallel so a
    big deck never overflows the model's output limit (the old whole-deck call
    truncated the JSON on ~10+ slide decks → 'returned nothing usable'). Structural
    transforms (compress / expand) change the slide count, so they stay whole-deck.
    """
    instr = _instruction(kind, option)
    if not instr:
        return deck, False, f"unknown transform '{kind}'"
    if not orchestrator.has_llm():
        return deck, False, "AI transforms need a provider (set DEEPSEEK_API_KEY)."
    if kind in _STRUCTURAL:
        return _transform_whole(deck, kind, option, instr)
    return _transform_per_slide(deck, kind, option, instr)


def _transform_per_slide(deck, kind, option, instr):
    import agents  # local import (agents imports orchestrator at load)
    results = agents.edit_slides(list(deck.slides), instr, deck.title or "", "")
    new_slides = [r[0] for r in results]
    try:
        out = DeckIR(version=deck.version, title=deck.title, subtitle=deck.subtitle,
                     author=deck.author, theme_key=deck.theme_key, brand=deck.brand,
                     slides=new_slides)
    except Exception:  # noqa: BLE001
        return deck, False, "transform produced an invalid deck — kept original"
    out, _ = auto_repair(out)
    if validate_deck_structure(out) or not out.slides:
        return deck, False, "transform produced structural errors — kept original"
    if _text_blob(out) == _text_blob(deck):
        tip = (" Try a clearer target, e.g. 'Hindi', or "
               "'Hinglish — write Hindi in Roman script mixed with English'."
               if kind == "translate" else " Try rephrasing the request.")
        return deck, False, f"The deck came back unchanged — '{option}' wasn't applied." + tip
    note = {"translate": f"Translated to {option}", "retarget": f"Retargeted for {option}",
            "tone": f"Tone → {option}"}.get(kind, "Transformed")
    return out, True, note


def _transform_whole(deck, kind, option, instr):
    # keep brand/theme out of the model's way; we re-attach them after
    payload = deck.model_dump()
    brand, theme = payload.get("brand"), payload.get("theme_key")
    user = f"{instr}\n\nDeck JSON:\n{json.dumps(payload, ensure_ascii=False)}"
    try:
        text = orchestrator._call_llm(orchestrator.provider(), _SYSTEM, user)
        data = orchestrator._extract_json(text)
    except Exception as e:  # noqa: BLE001
        return deck, False, f"transform failed: {e}"
    if not data or not isinstance(data.get("slides"), list):
        return deck, False, "transform returned nothing usable (deck too large) — kept original"

    data["brand"], data["theme_key"] = brand, theme or "midnight"
    try:
        out = DeckIR(**data)
    except Exception:  # noqa: BLE001
        from ir import SlideIR
        good = []
        for s in data.get("slides", []):
            try:
                good.append(SlideIR(**s).model_dump())
            except Exception:  # noqa: BLE001
                continue
        data["slides"] = good
        try:
            out = DeckIR(**data)
        except Exception:  # noqa: BLE001
            return deck, False, "transform produced an invalid deck"

    out, _ = auto_repair(out)
    if validate_deck_structure(out):
        return deck, False, "transform produced structural errors — kept original"
    if not out.slides:
        return deck, False, "transform produced an empty deck — kept original"

    n0, n1 = len(deck.slides), len(out.slides)
    note = {"compress": f"Compressed {n0} → {n1} slides",
            "expand": f"Expanded {n0} → {n1} slides"}.get(kind, "Transformed")
    return out, True, note
