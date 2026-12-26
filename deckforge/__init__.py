"""DeckForge -- a schema-driven AI presentation engine.

One typed Slide-JSON deck feeds two renderers:
  * html_render -> a self-contained, agency-tier HTML deck (+ PDF via Chrome)
  * pptx_render -> a NATIVE, fully editable PowerPoint file

Public API:
    from deckforge import build_deck, get_theme, render_html, render_pptx, validate
"""
from .assets import bar_chart, donut_chart, icon, line_chart, radar_chart
from .content import build_deck
from .html_render import render_html
from .pptx_render import render_pptx
from .schema import Deck, S, Slide, validate
from .theme import Theme, get_theme, list_themes

__all__ = [
    "build_deck", "get_theme", "list_themes", "Theme",
    "render_html", "render_pptx", "validate", "Deck", "Slide", "S",
    "icon", "bar_chart", "line_chart", "donut_chart", "radar_chart",
]
__version__ = "0.1.0"
