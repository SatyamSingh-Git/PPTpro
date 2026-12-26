"""
Deck persistence — JSON files on disk (Phase 0/1).

A deliberately simple, dependency-free store so the tool runs with zero infra.
In the full architecture (BUILD_PLAN Part C) this is Postgres JSONB; the
interface here is intentionally narrow (list/get/save/delete) so swapping the
backend later touches only this file.

All data stays inside e:\\PPT\\server\\data — nothing is written outside PPT.
"""
from __future__ import annotations

import json
import time
import uuid
from pathlib import Path
from typing import Any

from ir import DeckIR, migrate

DATA_DIR = Path(__file__).parent / "data"
DECKS_DIR = DATA_DIR / "decks"
EXPORTS_DIR = DATA_DIR / "exports"
VERSIONS_DIR = DATA_DIR / "versions"
TEMPLATES_DIR = Path(__file__).parent / "templates"   # curated starter decks (static)
for _d in (DECKS_DIR, EXPORTS_DIR, VERSIONS_DIR, TEMPLATES_DIR):
    _d.mkdir(parents=True, exist_ok=True)

MAX_VERSIONS = 30


def _now() -> float:
    return time.time()


def _path(deck_id: str) -> Path:
    return DECKS_DIR / f"{deck_id}.json"


def _write_atomic(p: Path, text: str) -> None:
    """Write via a temp file + os.replace so a crash mid-write can never leave a
    truncated/corrupt deck on disk (the JSON-store's worst failure mode)."""
    tmp = p.with_name(f".{p.name}.{uuid.uuid4().hex[:6]}.tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(p)


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def list_decks() -> list[dict[str, Any]]:
    """Lightweight metadata for the deck picker (no full slide payloads)."""
    out = []
    for p in DECKS_DIR.glob("*.json"):
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        deck = raw.get("deck", {})
        out.append({
            "id": raw.get("id", p.stem),
            "title": deck.get("title", "Untitled"),
            "theme_key": deck.get("theme_key", "midnight"),
            "slides": len(deck.get("slides", [])),
            "updated": raw.get("updated", 0),
        })
    out.sort(key=lambda d: d["updated"], reverse=True)
    return out


def get_deck(deck_id: str) -> tuple[DeckIR, dict[str, Any]] | None:
    p = _path(deck_id)
    if not p.exists():
        return None
    raw = json.loads(p.read_text(encoding="utf-8"))
    deck = DeckIR(**migrate(raw.get("deck", {})))
    meta = {k: raw.get(k) for k in ("id", "created", "updated", "rev")}
    return deck, meta


def current_rev(deck_id: str) -> int:
    """The on-disk revision counter (0 if the deck doesn't exist yet)."""
    p = _path(deck_id)
    if not p.exists():
        return 0
    try:
        return int(json.loads(p.read_text(encoding="utf-8")).get("rev", 0))
    except (OSError, json.JSONDecodeError, ValueError):
        return 0


def save_deck(deck: DeckIR, deck_id: str | None = None) -> str:
    deck_id = deck_id or new_id()
    p = _path(deck_id)
    created, rev = _now(), 0
    if p.exists():
        try:
            old = json.loads(p.read_text(encoding="utf-8"))
            created = old.get("created", created)
            rev = int(old.get("rev", 0))
        except (OSError, json.JSONDecodeError, ValueError):
            pass
    payload = {
        "id": deck_id,
        "created": created,
        "updated": _now(),
        "rev": rev + 1,                 # monotonic — lets a second tab detect clobbering
        "deck": deck.model_dump(),
    }
    _write_atomic(p, json.dumps(payload, indent=2, ensure_ascii=False))
    save_version(deck_id, deck)        # snapshot every save (Phase 6 — history)
    return deck_id


def delete_deck(deck_id: str) -> bool:
    p = _path(deck_id)
    ok = False
    if p.exists():
        p.unlink()
        ok = True
    vdir = VERSIONS_DIR / deck_id      # drop its history too
    if vdir.exists():
        for f in vdir.glob("*.json"):
            f.unlink()
        vdir.rmdir()
    return ok


# ---- version history (Phase 6 lite) ----------------------------------------
# Autosave snapshots are pruned to MAX_VERSIONS; NAMED restore points (a user
# clicked "save restore point") are kept forever and never auto-pruned.
def save_version(deck_id: str, deck: DeckIR, label: str = "") -> str:
    vdir = VERSIONS_DIR / deck_id
    vdir.mkdir(parents=True, exist_ok=True)
    ts = _now()
    vid = str(int(ts * 1000))
    _write_atomic(vdir / f"{vid}.json",
                  json.dumps({"ts": ts, "label": label or "", "deck": deck.model_dump()},
                             ensure_ascii=False))
    # prune only UNNAMED autosaves down to MAX_VERSIONS; keep all named ones
    autosaves = []
    for p in sorted(vdir.glob("*.json")):
        try:
            if not json.loads(p.read_text(encoding="utf-8")).get("label"):
                autosaves.append(p)
        except (OSError, json.JSONDecodeError):
            continue
    for old in autosaves[:-MAX_VERSIONS]:
        old.unlink()
    return vid


def list_versions(deck_id: str) -> list[dict[str, Any]]:
    vdir = VERSIONS_DIR / deck_id
    if not vdir.exists():
        return []
    out = []
    for p in sorted(vdir.glob("*.json"), reverse=True):
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        d = raw.get("deck", {})
        out.append({"vid": p.stem, "ts": raw.get("ts", 0), "label": raw.get("label", ""),
                    "title": d.get("title", "Untitled"),
                    "slides": len(d.get("slides", []))})
    return out


def get_version(deck_id: str, vid: str) -> DeckIR | None:
    p = VERSIONS_DIR / deck_id / f"{vid}.json"
    if not p.exists():
        return None
    raw = json.loads(p.read_text(encoding="utf-8"))
    return DeckIR(**migrate(raw.get("deck", {})))


# ---- starter templates (static curated decks) ------------------------------
def list_templates() -> list[dict[str, Any]]:
    out = []
    for p in sorted(TEMPLATES_DIR.glob("*.json")):
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        d = raw.get("deck", {})
        out.append({"id": raw.get("id", p.stem), "name": raw.get("name", p.stem),
                    "description": raw.get("description", ""),
                    "theme_key": raw.get("theme_key", d.get("theme_key", "midnight")),
                    "slides": len(d.get("slides", []))})
    return out


def get_template(tid: str) -> DeckIR | None:
    p = TEMPLATES_DIR / f"{tid}.json"
    if not p.exists():
        return None
    raw = json.loads(p.read_text(encoding="utf-8"))
    return DeckIR(**migrate(raw.get("deck", {})))
