"""
Phase 8 — Delivery & intelligence (own the moment the deck is presented).

  generate_speaker_notes(deck) — per-slide notes: what to actually SAY, concise,
                                 written into each slide's `notes`.
  prepare_qa(deck)             — likely tough audience questions + crisp answers,
                                 and objections + how to handle them.
  simulate_audience(deck, persona) — how a given reader (skeptical CFO, busy CEO,
                                 detail-obsessed engineer) reacts, with flags.

All are LLM features grounded ONLY in the deck's own content; each degrades to a
clear "needs a provider" message when no LLM is configured. Present mode itself is
pure client-side (web/app.js) — no server needed.
"""
from __future__ import annotations

import json

import orchestrator
from ir import DeckIR


def available() -> bool:
    return orchestrator.has_llm()


def _slide_digest(deck: DeckIR) -> list[dict]:
    out = []
    for i, sl in enumerate(deck.slides):
        texts = []

        def walk(v):
            if isinstance(v, str):
                texts.append(v)
            elif isinstance(v, dict):
                [walk(x) for x in v.values()]
            elif isinstance(v, (list, tuple)):
                [walk(x) for x in v]
        walk(sl.content)
        out.append({"i": i, "archetype": sl.archetype,
                    "text": " · ".join(t for t in texts if t)[:300]})
    return out


def generate_speaker_notes(deck: DeckIR) -> tuple[DeckIR, bool, str]:
    if not orchestrator.has_llm():
        return deck, False, "Speaker notes need an AI provider (set DEEPSEEK_API_KEY)."
    digest = _slide_digest(deck)
    system = ("You are a presentation coach. For each slide, write tight SPEAKER NOTES "
              "— what the presenter should say out loud (2-4 sentences), not a transcript "
              "of the slide. Ground them only in the provided content. "
              'Output ONLY JSON: {"notes": {"<index>": "<notes>"}}.')
    user = "Write speaker notes for each slide:\n" + json.dumps(digest, ensure_ascii=False)
    try:
        text = orchestrator._call_llm(orchestrator.provider(), system, user)
        data = orchestrator._extract_json(text) or {}
        notes = data.get("notes", {})
    except Exception as e:  # noqa: BLE001
        return deck, False, f"failed: {e}"
    d = deck.model_copy(deep=True)
    n = 0
    for k, v in notes.items():
        try:
            idx = int(k)
        except (ValueError, TypeError):
            continue
        if 0 <= idx < len(d.slides) and isinstance(v, str) and v.strip():
            d.slides[idx].notes = v.strip()
            n += 1
    return d, n > 0, f"Wrote speaker notes for {n} slides" if n else "No notes produced"


def prepare_qa(deck: DeckIR) -> dict:
    if not orchestrator.has_llm():
        return {"ok": False, "message": "Q&A prep needs an AI provider (set DEEPSEEK_API_KEY)."}
    digest = _slide_digest(deck)
    system = ("You are a tough but fair audience. Read this deck and anticipate the "
              "hardest QUESTIONS a smart skeptic would ask, with crisp suggested answers, "
              "and the strongest OBJECTIONS with how to handle them. Ground everything in "
              "the deck. Output ONLY JSON: "
              '{"qa": [{"q": str, "a": str}], "objections": [{"objection": str, "response": str}]}.')
    user = json.dumps({"title": deck.title, "slides": digest}, ensure_ascii=False)
    try:
        text = orchestrator._call_llm(orchestrator.provider(), system, user)
        data = orchestrator._extract_json(text) or {}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "message": f"failed: {e}"}
    return {"ok": True, "qa": data.get("qa", []), "objections": data.get("objections", [])}


def simulate_audience(deck: DeckIR, persona: str) -> dict:
    if not orchestrator.has_llm():
        return {"ok": False, "message": "Audience simulation needs an AI provider."}
    digest = _slide_digest(deck)
    system = (f"Read this deck as a {persona}. React honestly in that persona's voice: "
              f"what lands, what's missing, what raises doubt. Give a 0-100 confidence score "
              f"and concrete flags. Output ONLY JSON: "
              '{"score": int, "summary": str, "flags": [str], "wants": [str]}.')
    user = json.dumps({"title": deck.title, "slides": digest}, ensure_ascii=False)
    try:
        text = orchestrator._call_llm(orchestrator.provider(), system, user)
        data = orchestrator._extract_json(text) or {}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "message": f"failed: {e}"}
    data["ok"] = True
    return data
