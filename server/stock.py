"""
Modular stock-photo / icon search (Phase 8).

Same provider-registry shape as imagegen: each SOURCE self-describes availability
and returns a normalized list of results `{id, thumb, url, alt, credit, source}`.
The DeepSeek budget is untouched — sources are plain image APIs (the AI only ever
picks keywords elsewhere). Iconify needs no key (icon SVGs); Unsplash/Pexels need
their own access key. `search()` falls back across configured sources; nothing
raises to the caller.

  unsplash — UNSPLASH_ACCESS_KEY
  pexels   — PEXELS_API_KEY
  iconify  — keyless (line/solid icons as SVG)
"""
from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request


def _get_json(url, headers=None, timeout=15):
    req = urllib.request.Request(url, headers=headers or {"User-Agent": "DeckForge/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310
        return json.loads(r.read().decode())


# ----------------------------------------------------------------- sources
def _unsplash(query, n):
    key = os.getenv("UNSPLASH_ACCESS_KEY")
    q = urllib.parse.quote(query)
    data = _get_json(f"https://api.unsplash.com/search/photos?query={q}&per_page={n}&orientation=landscape",
                     {"Authorization": f"Client-ID {key}", "Accept-Version": "v1"})
    out = []
    for r in data.get("results", []):
        out.append({"id": r.get("id"), "thumb": r["urls"]["small"], "url": r["urls"]["regular"],
                    "alt": r.get("alt_description") or query,
                    "credit": (r.get("user") or {}).get("name", ""), "source": "unsplash"})
    return out


def _pexels(query, n):
    key = os.getenv("PEXELS_API_KEY")
    q = urllib.parse.quote(query)
    data = _get_json(f"https://api.pexels.com/v1/search?query={q}&per_page={n}&orientation=landscape",
                     {"Authorization": key})
    out = []
    for r in data.get("photos", []):
        out.append({"id": r.get("id"), "thumb": r["src"]["medium"], "url": r["src"]["large"],
                    "alt": r.get("alt") or query, "credit": r.get("photographer", ""), "source": "pexels"})
    return out


def _iconify(query, n):
    q = urllib.parse.quote(query)
    data = _get_json(f"https://api.iconify.design/search?query={q}&limit={max(n, 16)}")
    out = []
    for name in (data.get("icons") or [])[:n]:
        svg = f"https://api.iconify.design/{name.replace(':', '/')}.svg"
        out.append({"id": name, "thumb": svg, "url": svg, "alt": name.split(":")[-1].replace("-", " "),
                    "credit": name.split(":")[0], "source": "iconify"})
    return out


SOURCES = {
    "unsplash": {"fn": _unsplash, "env": "UNSPLASH_ACCESS_KEY", "label": "Unsplash", "kind": "photo"},
    "pexels": {"fn": _pexels, "env": "PEXELS_API_KEY", "label": "Pexels", "kind": "photo"},
    "iconify": {"fn": _iconify, "env": "", "label": "Iconify (icons)", "kind": "icon"},
}


def _available(name) -> bool:
    s = SOURCES[name]
    return (not s["env"]) or bool(os.getenv(s["env"]))


def status() -> dict:
    return {"sources": [{"name": n, "label": s["label"], "kind": s["kind"],
                         "available": _available(n)} for n, s in SOURCES.items()],
            "has_photo": any(_available(n) for n, s in SOURCES.items() if s["kind"] == "photo")}


def search(query: str, source: str = "", n: int = 16) -> list[dict]:
    """Search a source (or the best available). Returns [] gracefully on any error."""
    query = (query or "").strip()
    if not query:
        return []
    order = [source] if source in SOURCES and _available(source) else \
        [n for n in ("unsplash", "pexels", "iconify") if _available(n)]
    for name in order:
        try:
            res = SOURCES[name]["fn"](query, n)
            if res:
                return res
        except Exception:  # noqa: BLE001
            continue
    return []
