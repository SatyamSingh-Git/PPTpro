"""
Modular AI image generation (Phase 8).

Provider-agnostic, exactly like the LLM router: a registry of PROVIDERS, each
self-describing its availability and generating PNG/JPG BYTES from a prompt. The
active provider is chosen by env `IMAGE_PROVIDER` (or auto: the first configured
real provider, else the always-available built-in). Adding a new model/provider =
one class with `.available()` + `.generate()` and one registry line — no caller
changes. Each provider reads its OWN key + model env, so swapping the *model*
(e.g. Flux → SDXL) is also just an env var.

  builtin   — Pillow procedural art (offline, free; also used as fallback)
  openai    — OPENAI_API_KEY            (+ OPENAI_IMAGE_MODEL, default gpt-image-1)
  fal       — FAL_KEY                   (+ FAL_IMAGE_MODEL, default fal-ai/flux/schnell)
  replicate — REPLICATE_API_TOKEN       (+ REPLICATE_IMAGE_MODEL)
  stability — STABILITY_API_KEY         (+ STABILITY_IMAGE_MODEL)

Nothing here ever raises to the caller un-handled: generate() returns
(bytes, provider_name) or raises a clean ValueError the endpoint turns into a 400.
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import time
import urllib.request

# ------------------------------------------------------------------ size helper
def _dims(size: str | None) -> tuple[int, int]:
    s = (size or "16:9").lower().strip()
    table = {"16:9": (1536, 864), "4:3": (1200, 900), "1:1": (1024, 1024),
             "square": (1024, 1024), "3:2": (1280, 854), "9:16": (864, 1536),
             "portrait": (864, 1152), "wide": (1536, 864)}
    if s in table:
        return table[s]
    if "x" in s:
        try:
            w, h = s.split("x"); return max(64, int(w)), max(64, int(h))
        except ValueError:
            pass
    return (1536, 864)


def _http_json(url, payload, headers, timeout=120):
    data = json.dumps(payload).encode()
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310
        return json.loads(r.read().decode())


def _http_bytes(url, headers=None, timeout=60):
    req = urllib.request.Request(url, headers=headers or {"User-Agent": "DeckForge/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310
        return r.read(25 * 1024 * 1024)


# ============================================================== built-in (Pillow)
def _builtin_generate(prompt: str, *, size="16:9", palette=None, **_) -> bytes:
    """On-theme abstract art: soft mesh of blurred colour blobs + grain. Deterministic
    per prompt so the same prompt yields the same image. Always available, offline."""
    from PIL import Image, ImageDraw, ImageFilter
    import random
    w, h = _dims(size)
    seed = int(hashlib.sha1((prompt or "art").encode()).hexdigest()[:8], 16)
    rng = random.Random(seed)
    pal = [c for c in (palette or []) if isinstance(c, str) and c.startswith("#")] or \
          ["#7C5CFF", "#22D3EE", "#0A0A12", "#F5A524"]
    def rgb(hexc):
        c = hexc.lstrip("#")
        return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))
    base = rgb(pal[-1] if len(pal) > 2 else "#0A0A12")
    img = Image.new("RGB", (w, h), base)
    blob = Image.new("RGB", (w, h), base)
    bd = ImageDraw.Draw(blob)
    for _ in range(7):
        col = rgb(rng.choice(pal))
        cx, cy = rng.randint(0, w), rng.randint(0, h)
        r = rng.randint(int(w * 0.18), int(w * 0.5))
        bd.ellipse([cx - r, cy - r, cx + r, cy + r], fill=col)
    blob = blob.filter(ImageFilter.GaussianBlur(radius=int(w * 0.09)))
    img = Image.blend(img, blob, 0.92)
    # faint diagonal sheen
    sheen = Image.new("L", (w, h), 0)
    sd = ImageDraw.Draw(sheen)
    for i in range(0, w + h, 26):
        sd.line([(i, 0), (i - h, h)], fill=rng.randint(4, 12), width=2)
    img = Image.composite(Image.new("RGB", (w, h), (255, 255, 255)), img,
                          sheen.filter(ImageFilter.GaussianBlur(2)))
    buf = io.BytesIO(); img.save(buf, "PNG"); return buf.getvalue()


# ================================================================ real providers
def _openai_generate(prompt, *, size="16:9", **_) -> bytes:
    key = os.getenv("OPENAI_API_KEY")
    model = os.getenv("OPENAI_IMAGE_MODEL", "gpt-image-1")
    w, h = _dims(size)
    osize = "1536x1024" if w >= h else "1024x1536"
    if w == h:
        osize = "1024x1024"
    out = _http_json("https://api.openai.com/v1/images/generations",
                     {"model": model, "prompt": prompt, "size": osize, "n": 1},
                     {"Authorization": f"Bearer {key}"})
    d0 = out["data"][0]
    if d0.get("b64_json"):
        return base64.b64decode(d0["b64_json"])
    return _http_bytes(d0["url"])


def _fal_generate(prompt, *, size="16:9", **_) -> bytes:
    key = os.getenv("FAL_KEY")
    model = os.getenv("FAL_IMAGE_MODEL", "fal-ai/flux/schnell")
    w, h = _dims(size)
    fsize = "landscape_16_9" if w > h else ("portrait_16_9" if h > w else "square_hd")
    out = _http_json(f"https://fal.run/{model}",
                     {"prompt": prompt, "image_size": fsize, "num_images": 1},
                     {"Authorization": f"Key {key}"})
    imgs = out.get("images") or out.get("image") or []
    if isinstance(imgs, dict):
        imgs = [imgs]
    if not imgs:
        raise ValueError("fal returned no image")
    return _http_bytes(imgs[0]["url"])


def _replicate_generate(prompt, *, size="16:9", **_) -> bytes:
    key = os.getenv("REPLICATE_API_TOKEN")
    model = os.getenv("REPLICATE_IMAGE_MODEL", "black-forest-labs/flux-schnell")
    headers = {"Authorization": f"Bearer {key}"}
    pred = _http_json(f"https://api.replicate.com/v1/models/{model}/predictions",
                      {"input": {"prompt": prompt, "aspect_ratio": "16:9"}},
                      {**headers, "Prefer": "wait"})
    for _ in range(40):
        status = pred.get("status")
        if status == "succeeded":
            out = pred.get("output")
            url = out[0] if isinstance(out, list) else out
            return _http_bytes(url)
        if status in ("failed", "canceled"):
            raise ValueError(f"replicate {status}")
        time.sleep(1.5)
        pred = json.loads(_http_bytes(pred["urls"]["get"], headers).decode())
    raise ValueError("replicate timed out")


def _stability_generate(prompt, *, size="16:9", **_) -> bytes:
    # Stability uses multipart; do a minimal multipart POST.
    key = os.getenv("STABILITY_API_KEY")
    model = os.getenv("STABILITY_IMAGE_MODEL", "sd3.5-large")
    boundary = "----dfboundary"
    w, h = _dims(size)
    ar = "16:9" if w > h else ("9:16" if h > w else "1:1")
    parts = []
    for k, v in (("prompt", prompt), ("model", model), ("aspect_ratio", ar), ("output_format", "png")):
        parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n")
    body = ("".join(parts) + f"--{boundary}--\r\n").encode()
    req = urllib.request.Request("https://api.stability.ai/v2beta/stable-image/generate/sd3",
                                 data=body, headers={"Authorization": f"Bearer {key}",
                                 "Accept": "image/*", "Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(req, timeout=120) as r:  # noqa: S310
        return r.read(25 * 1024 * 1024)


# ===================================================================== registry
class _Provider:
    def __init__(self, name, env_key, fn, label, builtin=False):
        self.name, self.env_key, self.fn, self.label, self.builtin = name, env_key, fn, label, builtin

    def available(self) -> bool:
        return self.builtin or bool(os.getenv(self.env_key))


PROVIDERS = {
    "builtin": _Provider("builtin", "", _builtin_generate, "Built-in art (offline)", builtin=True),
    "openai": _Provider("openai", "OPENAI_API_KEY", _openai_generate, "OpenAI"),
    "fal": _Provider("fal", "FAL_KEY", _fal_generate, "fal.ai (Flux)"),
    "replicate": _Provider("replicate", "REPLICATE_API_TOKEN", _replicate_generate, "Replicate"),
    "stability": _Provider("stability", "STABILITY_API_KEY", _stability_generate, "Stability AI"),
}


def _select() -> _Provider:
    want = (os.getenv("IMAGE_PROVIDER") or "").strip().lower()
    if want in PROVIDERS and PROVIDERS[want].available():
        return PROVIDERS[want]
    for name in ("openai", "fal", "replicate", "stability"):   # first configured real provider
        if PROVIDERS[name].available():
            return PROVIDERS[name]
    return PROVIDERS["builtin"]


def status() -> dict:
    sel = _select()
    return {"active": sel.name,
            "providers": [{"name": p.name, "label": p.label, "available": p.available(),
                           "model": os.getenv(p.name.upper() + "_IMAGE_MODEL", "") if not p.builtin else ""}
                          for p in PROVIDERS.values()],
            "has_real": any(p.available() and not p.builtin for p in PROVIDERS.values())}


def generate(prompt: str, *, size="16:9", palette=None, provider: str | None = None) -> tuple[bytes, str]:
    """Return (image_bytes, provider_name). Honours an explicit provider; otherwise
    auto-selects. Falls back to the built-in generator if a real provider errors."""
    prompt = (prompt or "").strip()
    if not prompt:
        raise ValueError("empty prompt")
    p = PROVIDERS.get((provider or "").lower()) if provider else _select()
    if not p or not p.available():
        p = _select()
    try:
        return p.fn(prompt, size=size, palette=palette), p.name
    except Exception as e:  # noqa: BLE001 — never hard-fail; fall back to offline art
        if p.builtin:
            raise ValueError(f"image generation failed: {e}")
        return _builtin_generate(prompt, size=size, palette=palette), "builtin"
