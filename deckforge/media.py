"""
Image resolution for the renderers (engine-pure, no server deps).

The IR stores an image `src` as one of: a served asset URL (`/api/assets/<id>`),
an external `http(s)://` URL, a `data:` URI, or a local file path. The HTML
renderer can emit most of these straight into `<img src>`, but:
  * the PPTX renderer needs real BYTES on disk (python-pptx `add_picture`), and
  * portable export (file:// PDF / standalone HTML) needs images INLINED as data
    URIs, because `/api/assets/<id>` only resolves while the server is running.

`resolve(src, asset_dir)` returns a local file path (downloading/decoding+caching
as needed); `to_data_uri(src, asset_dir)` returns an inlineable data URI. Both are
defensive: anything unresolvable returns None / the original src, never raises.
"""
from __future__ import annotations

import base64
import hashlib
import tempfile
import urllib.request
from pathlib import Path

_CACHE = Path(tempfile.gettempdir()) / "deckforge_imgcache"
_CACHE.mkdir(parents=True, exist_ok=True)

_MIME = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg",
         "gif": "image/gif", "webp": "image/webp", "svg": "image/svg+xml"}


def _ext_of(src: str, default: str = "png") -> str:
    tail = src.rsplit("/", 1)[-1].rsplit("?", 1)[0]
    ext = tail.rsplit(".", 1)[-1].lower() if "." in tail else ""
    return ext if ext in _MIME else default


def _asset_id(src: str) -> str | None:
    s = src.strip()
    for pre in ("/api/assets/", "asset://", "asset:"):
        if s.startswith(pre):
            return s[len(pre):].lstrip("/")
    return None


def resolve(src: str, asset_dir: str | Path | None = None) -> str | None:
    """Return a local file path for `src`, or None if it can't be resolved."""
    if not src or not isinstance(src, str):
        return None
    s = src.strip()
    # data URI → decode + cache
    if s.startswith("data:"):
        try:
            header, b64 = s.split(",", 1)
            ext = "png"
            if "image/" in header:
                ext = header.split("image/", 1)[1].split(";", 1)[0]
                ext = {"jpeg": "jpg", "svg+xml": "svg"}.get(ext, ext)
            data = base64.b64decode(b64)
            return _cache_write(hashlib.sha1(s.encode()).hexdigest(), ext, data)
        except Exception:  # noqa: BLE001
            return None
    # served asset id → asset_dir/<id>
    aid = _asset_id(s)
    if aid is not None:
        if "/" in aid or "\\" in aid or ".." in aid or not asset_dir:
            return None
        p = Path(asset_dir) / aid
        return str(p) if p.exists() else None
    # external URL → download + cache
    if s.startswith(("http://", "https://")):
        key = hashlib.sha1(s.encode()).hexdigest()
        cached = _cache_find(key)
        if cached:
            return cached
        try:
            req = urllib.request.Request(s, headers={"User-Agent": "DeckForge/1.0"})
            with urllib.request.urlopen(req, timeout=15) as r:  # noqa: S310 — image fetch
                data = r.read(20 * 1024 * 1024)
            return _cache_write(key, _ext_of(s), data)
        except Exception:  # noqa: BLE001
            return None
    # local file path
    p = Path(s)
    return str(p) if p.exists() else None


def to_data_uri(src: str, asset_dir: str | Path | None = None) -> str:
    """Inline an image as a data: URI (for portable HTML/PDF). Returns the original
    src unchanged if it's already a data URI or can't be resolved."""
    if not src or not isinstance(src, str) or src.startswith("data:"):
        return src
    local = resolve(src, asset_dir)
    if not local:
        return src
    try:
        data = Path(local).read_bytes()
        ext = _ext_of(local, _ext_of(src))
        mime = _MIME.get(ext, "image/png")
        return f"data:{mime};base64,{base64.b64encode(data).decode()}"
    except Exception:  # noqa: BLE001
        return src


def _cache_write(key: str, ext: str, data: bytes) -> str:
    p = _CACHE / f"{key}.{ext if ext in _MIME else 'png'}"
    p.write_bytes(data)
    return str(p)


def _cache_find(key: str) -> str | None:
    for p in _CACHE.glob(f"{key}.*"):
        return str(p)
    return None
