"""
Deck data model + pre-render validation.

A Deck is a list of Slides. Each Slide has an `archetype` (which layout to use)
and a `content` dict. The SAME slide objects feed both the HTML renderer and the
editable-PPTX renderer, so design stays identical across formats.

validate() runs the industry-standard checks (word/line density, WCAG contrast,
font/colour caps) and returns human-readable warnings -- the "anti-pattern
detector" that keeps AI output from looking bad.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .theme import Theme, contrast_ratio


@dataclass
class Slide:
    archetype: str
    content: dict[str, Any] = field(default_factory=dict)
    notes: str = ""
    design: dict[str, Any] = field(default_factory=dict)   # per-slide style overrides
    media: list[dict[str, Any]] = field(default_factory=list)  # placed images (bbox 0..1)
    bg_image: str = ""                                     # full-bleed background image src
    bg_scrim: float = 0.0                                  # 0..1 darkening over bg image

    def get(self, key: str, default: Any = None) -> Any:
        return self.content.get(key, default)


def S(archetype: str, notes: str = "", **content: Any) -> Slide:
    return Slide(archetype=archetype, content=content, notes=notes)


@dataclass
class Deck:
    title: str
    theme_key: str
    slides: list[Slide]
    subtitle: str = ""
    author: str = ""
    sources: list[dict[str, Any]] = field(default_factory=list)  # research citations
    format: str = "wide"   # Magic Resize canvas: wide | classic | square | story


# ---- validation -------------------------------------------------------------
# Fields that are citations/metadata, not slide copy -- excluded from density.
_META_KEYS = {"caption", "footer", "attribution", "source", "period", "cta", "num"}
# Display text whose width is constrained, so an over-long single line overflows.
_DISPLAY_KEYS = {"title", "quote"}
# Archetypes that legitimately hold more text (lists, grids, tables).
_HEAVY = {"table", "comparison", "bento", "agenda", "pricing", "process",
          "split", "kpi", "chart", "diagram"}


def _iter_strings(content: dict[str, Any]):
    """Yield (key, text) for human-readable strings, walking nested lists/dicts."""
    def walk(key, val):
        if isinstance(val, str):
            yield key, val
        elif isinstance(val, dict):
            for k, v in val.items():
                yield from walk(k, v)
        elif isinstance(val, (list, tuple)):
            for v in val:
                yield from walk(key, v)
    for k, v in content.items():
        yield from walk(k, v)


def validate(deck: Deck, theme: Theme) -> list[str]:
    """Real anti-pattern checks: WCAG contrast, slide word-density, display-line
    overflow, and unbroken-token overflow. Tuned to flag genuine problems only."""
    warnings: list[str] = []
    pal = theme.palette

    # 1. WCAG contrast: primary text on bg and on surface; accent legibility
    for where, bg in (("bg", pal.bg), ("surface", pal.surface)):
        cr = contrast_ratio(pal.text, bg)
        if cr < theme.min_contrast:
            warnings.append(
                f"[contrast] body text on {where} is {cr}:1 (< {theme.min_contrast}:1 AA)")
    if contrast_ratio(pal.primary, pal.bg) < 3.0:
        warnings.append(
            f"[contrast] primary accent on bg is "
            f"{contrast_ratio(pal.primary, pal.bg)}:1 (aim >= 3:1)")

    # 2. per-slide checks
    for i, sl in enumerate(deck.slides, 1):
        words = 0
        for key, txt in _iter_strings(sl.content):
            if key in _META_KEYS:
                continue
            words += len(txt.split())
            # display text is width-limited -> a long physical line overflows
            if key in _DISPLAY_KEYS:
                longest = max((len(line) for line in txt.split("\n")), default=0)
                if longest > 64:
                    warnings.append(
                        f"[slide {i} {sl.archetype}] {key} line ~{longest} chars; "
                        f"may overflow on a wide display")
            # an unbroken token wider than a column always overflows
            for tok in txt.split():
                if len(tok) > 28:
                    warnings.append(
                        f"[slide {i} {sl.archetype}] unbreakable token '{tok[:24]}…'")
        cap = theme.max_words * (3 if sl.archetype in _HEAVY else 1)
        if words > cap:
            warnings.append(
                f"[slide {i} {sl.archetype}] ~{words} words (> {cap}); one idea per slide")

    return warnings
