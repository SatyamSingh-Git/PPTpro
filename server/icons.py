"""
Semantic icon search — free-text concept → the best icon, offline.

Two backends, same interface:
  * lexical (default, zero-dependency): tag/synonym overlap over the icon
    catalogue. Deterministic, instant, no model download — fits DeckForge's
    cost-sensitive/offline ethos and degrades to a safe placeholder.
  * embedding (opt-in): set DECKFORGE_ICON_EMBED=1 with `fastembed` installed.
    Embeds "<name> || <tags>" once into a cached on-disk vectorstore (MiniLM
    ONNX, the Presenton approach) and does cosine search. Catches matches the
    lexical layer misses ("propel" → rocket) at the cost of a one-time model pull.

Either way, an unknown query never errors — it falls back to the lexical resolver,
which itself falls back to a placeholder. (Presenton's embed-bold-only/swap-weight
trick is icon-FILE-family specific; DeckForge's icons are single-weight inline
SVGs, so weight-swap is N/A here.)
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from deckforge.assets import (_ICON_PATHS, _ICON_TAGS, list_icons, resolve_icon,
                              search_icons)

_VEC_PATH = Path(__file__).parent / "data" / "icons_vec.json"
_MODEL = os.environ.get("DECKFORGE_ICON_EMBED_MODEL", "BAAI/bge-small-en-v1.5")
_store: dict | None = None        # {"model":..., "names":[...], "vecs":[[...]]}
_embedder = None


def embed_enabled() -> bool:
    return os.environ.get("DECKFORGE_ICON_EMBED", "").strip().lower() in ("1", "true", "yes")


def _doc(name: str) -> str:
    return f"{name} || {_ICON_TAGS.get(name, '')}"


def _get_embedder():
    global _embedder
    if _embedder is None:
        from fastembed import TextEmbedding   # optional dep
        _embedder = TextEmbedding(model_name=_MODEL)
    return _embedder


def _embed(texts: list[str]) -> list[list[float]]:
    return [list(map(float, v)) for v in _get_embedder().embed(texts)]


def _load_store() -> dict | None:
    """Build (once) or load the cached icon vectorstore. None if embeddings are
    unavailable — caller falls back to lexical search."""
    global _store
    if _store is not None:
        return _store or None
    if not embed_enabled():
        _store = {}
        return None
    try:
        names = list_icons()
        if _VEC_PATH.exists():
            cached = json.loads(_VEC_PATH.read_text(encoding="utf-8"))
            if cached.get("model") == _MODEL and cached.get("names") == names:
                _store = cached
                return _store
        vecs = _embed([_doc(n) for n in names])     # cold build
        _store = {"model": _MODEL, "names": names, "vecs": vecs}
        _VEC_PATH.parent.mkdir(parents=True, exist_ok=True)
        _VEC_PATH.write_text(json.dumps(_store), encoding="utf-8")
        return _store
    except Exception:  # noqa: BLE001  — fastembed missing / model pull failed
        _store = {}
        return None


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = sum(x * x for x in a) ** 0.5 or 1.0
    nb = sum(y * y for y in b) ** 0.5 or 1.0
    return dot / (na * nb)


def _embed_search(query: str, k: int) -> list[dict]:
    store = _load_store()
    if not store:
        return []
    try:
        qv = _embed([query])[0]
    except Exception:  # noqa: BLE001
        return []
    scored = sorted(((round(_cosine(qv, v), 3), n) for n, v in zip(store["names"], store["vecs"])),
                    reverse=True)
    return [{"name": n, "score": s} for s, n in scored[:k]]


# ---- public API -------------------------------------------------------------
def resolve(query: str) -> str:
    """Best single icon name for a free-text concept (embedding-first if enabled,
    else lexical). Always returns a real catalogue name."""
    q = (query or "").strip().lower()
    if q in _ICON_PATHS:
        return q
    if embed_enabled():
        hits = _embed_search(q, 1)
        if hits and hits[0]["score"] >= 0.45:    # confident enough to trust
            return hits[0]["name"]
    return resolve_icon(q)


def search(query: str, k: int = 8) -> dict:
    """Ranked matches for an icon picker, plus which backend answered."""
    if embed_enabled():
        hits = _embed_search(query, k)
        if hits:
            return {"backend": "embedding", "query": query, "results": hits}
    return {"backend": "lexical", "query": query, "results": search_icons(query, k)}
