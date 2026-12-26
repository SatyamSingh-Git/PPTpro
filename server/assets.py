"""
Image/media asset store — local, dependency-light (Phase 8: media pipeline).

Bytes in (uploaded / fetched / AI-generated) → a stable id + a file on disk under
server/data/assets. Served by /api/assets/{id}. The IR references images by that
URL (or any external URL / data-URI); the PPTX renderer resolves them to bytes via
deckforge.media. Like the deck store, this is a deliberately simple file backend so
the tool runs with zero infra; the narrow interface lets it become object storage
later without touching callers.
"""
from __future__ import annotations

import io
import time
import uuid
from pathlib import Path

ASSETS_DIR = Path(__file__).parent / "data" / "assets"
ASSETS_DIR.mkdir(parents=True, exist_ok=True)

# extension → mime for serving
MIME = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg",
        "gif": "image/gif", "webp": "image/webp", "svg": "image/svg+xml"}
_MAX_BYTES = 12 * 1024 * 1024   # 12 MB guard


def _sniff_ext(data: bytes) -> str:
    """Best-effort image type from the bytes (Pillow for raster, text scan for SVG)."""
    head = data[:512].lstrip()
    if head[:4] == b"<svg" or (head[:5] == b"<?xml" and b"<svg" in data[:2048]):
        return "svg"
    try:
        from PIL import Image
        fmt = (Image.open(io.BytesIO(data)).format or "").lower()
        return {"jpeg": "jpg", "png": "png", "gif": "gif", "webp": "webp"}.get(fmt, "png")
    except Exception:  # noqa: BLE001
        return "png"


def save(data: bytes, ext: str | None = None) -> str:
    """Persist image bytes; return the asset id (which includes its extension)."""
    if not data:
        raise ValueError("empty image data")
    if len(data) > _MAX_BYTES:
        raise ValueError("image too large (max 12 MB)")
    ext = (ext or _sniff_ext(data)).lower().lstrip(".")
    if ext not in MIME:
        ext = "png"
    aid = f"{uuid.uuid4().hex[:16]}.{ext}"
    (ASSETS_DIR / aid).write_bytes(data)
    return aid


def path(aid: str) -> Path | None:
    """Resolve an asset id (or a /api/assets/<id> URL) to its file path."""
    aid = (aid or "").rsplit("/", 1)[-1]
    if not aid or "/" in aid or "\\" in aid or ".." in aid:
        return None
    p = ASSETS_DIR / aid
    return p if p.exists() else None


def url(aid: str) -> str:
    return f"/api/assets/{aid}"


def mime_for(aid: str) -> str:
    return MIME.get(aid.rsplit(".", 1)[-1].lower(), "application/octet-stream")


def exists(aid: str) -> bool:
    return path(aid) is not None


def delete(aid: str) -> bool:
    p = path(aid)
    if p:
        p.unlink()
        return True
    return False


def list_assets() -> list[dict]:
    out = []
    for p in sorted(ASSETS_DIR.glob("*.*"), key=lambda f: f.stat().st_mtime, reverse=True):
        out.append({"id": p.name, "url": url(p.name), "bytes": p.stat().st_size,
                    "updated": p.stat().st_mtime})
    return out
