"""
Slide formats for Magic Resize — one IR, many canvases.

The SAME deck IR renders into any of these by changing the canvas the renderers
target (no re-authoring). HTML/SVG reflows into every format (the headline
capability — social, story, one-pager, web, PDF); PPTX honours the two standard
PowerPoint sizes (16:9, 4:3) and falls back to 16:9 for the social formats
(PowerPoint isn't a social-post tool, and our native-shape layouts are tuned to a
7.5in-tall canvas).
"""
from __future__ import annotations

# w/h are HTML logical pixels; pptx is (width_in, height_in) or None (use 16:9).
FORMATS: dict[str, dict] = {
    "wide":    {"name": "Widescreen 16:9", "w": 1280, "h": 720,  "pptx": (13.333, 7.5), "icon": "crop_16_9"},
    "classic": {"name": "Standard 4:3",    "w": 1000, "h": 750,  "pptx": (10.0, 7.5),   "icon": "crop_5_4"},
    "square":  {"name": "Square 1:1",      "w": 1080, "h": 1080, "pptx": None,          "icon": "crop_square"},
    "story":   {"name": "Story 9:16",      "w": 1080, "h": 1920, "pptx": None,          "icon": "crop_portrait"},
}
DEFAULT = "wide"


def get(fmt: str | None) -> dict:
    return FORMATS.get(fmt or DEFAULT, FORMATS[DEFAULT])


def dims(fmt: str | None) -> tuple[int, int]:
    f = get(fmt)
    return f["w"], f["h"]


def pptx_size(fmt: str | None) -> tuple[float, float]:
    """Slide size in inches. Social formats fall back to 16:9 (height stays 7.5 so
    the native-shape builders never break)."""
    return get(fmt).get("pptx") or FORMATS["wide"]["pptx"]
