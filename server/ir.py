"""
DeckForge Intent IR — the versioned contract (Phase 0).

This is the architectural keystone from BUILD_PLAN.md: a single typed Slide-JSON
that *everything imports into and renders out of*. It is intentionally a thin,
permissive-but-validated envelope around the existing `deckforge` engine so the
two renderers (HTML + editable PPTX) keep working unchanged.

  IR (JSON)  ──to_deck()──►  deckforge.Deck/Slide  ──►  HTML / PPTX / PDF
  deckforge.Deck  ──from_deck()──►  IR (JSON)

`SCHEMA_VERSION` is bumped on any breaking change; `migrate()` upgrades old decks
on read so saved decks never break (failure-mode #20 in the build plan).
"""
from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, Field, field_validator

from deckforge import Deck as EngineDeck
from deckforge import Slide as EngineSlide
from deckforge import list_themes

SCHEMA_VERSION = 1

# Archetypes the engine can render today. The IR validates against this set so a
# bad archetype is caught before it reaches a renderer (which would silently
# fall back to a bare title).
ARCHETYPES = [
    "cover", "section", "agenda", "kpi", "stat", "bento", "comparison",
    "process", "timeline", "funnel", "pyramid", "cycle", "diagram", "dashboard",
    "table", "gantt", "split", "chart", "pricing", "quote", "cta",
]

# Conceptual-graphic kinds the `diagram` archetype can draw (Gamma's visual
# vocabulary). The IR keeps this list so the editor/architect can offer them and
# `validate_slide` can flag an unknown kind before render.
DIAGRAM_KINDS = [
    "road", "chain", "arrows", "arrow_bars", "steps", "bubbles", "cluster",
    "pillars", "concentric", "bullseye", "iceberg", "orbit", "gears", "infinity",
    "hub", "venn", "versus", "quadrant", "layers", "funnel3d", "pyramid3d",
    "puzzle", "swoosh", "diamonds", "bullet", "swot", "gauge", "org",
]

# What each diagram kind is for — drives the architect's choice + the editor menu.
DIAGRAM_INFO: dict[str, str] = {
    "road":       "A winding journey/roadmap of 3-6 ordered stops.",
    "chain":      "Interlocking links — dependent, connected steps.",
    "arrows":     "A chevron/arrow sequence — a directional flow of stages.",
    "arrow_bars": "Arrow bars of growing length — ranking, growth, priority.",
    "steps":      "An ascending staircase — progress, maturity, escalation.",
    "bubbles":    "Sized circles in a row — proportional items / rankings.",
    "cluster":    "A hub ringed by connected circles — an ecosystem/network.",
    "pillars":    "Columns on a base — the pillars/foundations of a strategy.",
    "concentric": "Nested rings/diamonds — layers from broad context to core.",
    "bullseye":   "A filled target — priorities radiating from a central goal.",
    "iceberg":    "Visible tip vs hidden mass — what's seen vs what underlies it.",
    "orbit":      "A core with satellites on an orbit — a solar-system/ecosystem.",
    "gears":      "Meshed gears — interlocking systems/forces that drive each other.",
    "infinity":   "A figure-8 loop — a continuous, two-sided, never-ending cycle.",
    "hub":        "A central node radiating to (ideas) or from (inputs) branches.",
    "venn":       "Overlapping circles — shared ground between 2-3 sets.",
    "versus":     "Two opposing panels — a head-to-head comparison.",
    "quadrant":   "A 2x2 matrix — items positioned on two axes.",
    "layers":     "Stacked isometric slabs — a layered stack / tech stack / building.",
    "funnel3d":   "A 3D tapering funnel — conversion / filtering stages.",
    "pyramid3d":  "A 3D layered pyramid — a hierarchy, apex-first.",
    "puzzle":     "Interlocking puzzle pieces — parts that fit into a whole.",
    "swoosh":     "A sweeping rising arc — a trajectory toward a goal with milestones.",
    "diamonds":   "A diagonal cascade of diamonds — a value chain / milestone path.",
    "bullet":     "Progress-to-target bars — actual vs goal with qualitative bands (KPIs, OKRs).",
    "swot":       "A four-panel SWOT — Strengths / Weaknesses / Opportunities / Threats.",
    "gauge":      "A dial / speedometer — one value against a min-max range and a target.",
    "org":        "A top-down hierarchy tree — org charts, reporting lines, taxonomies.",
}

# Human-facing description of what each archetype is for — used by the AI
# orchestrator and the editor's "add slide" menu.
ARCHETYPE_INFO: dict[str, dict[str, str]] = {
    "cover":      {"label": "Cover",      "use": "Title slide / deck opener."},
    "section":    {"label": "Section",    "use": "Numbered divider between parts."},
    "agenda":     {"label": "Agenda",     "use": "Ordered list of what's inside."},
    "kpi":        {"label": "KPIs",       "use": "2-4 headline metrics with deltas."},
    "stat":       {"label": "Big Stat",   "use": "One huge number + context."},
    "bento":      {"label": "Bento grid", "use": "3-6 feature/point tiles with icons."},
    "comparison": {"label": "Comparison", "use": "Table comparing options across rows."},
    "process":    {"label": "Process",    "use": "3-5 sequential steps."},
    "timeline":   {"label": "Timeline",   "use": "Dated milestones along a line (roadmaps, history)."},
    "funnel":     {"label": "Funnel",     "use": "Conversion / stage funnel with shrinking bands + values."},
    "pyramid":    {"label": "Pyramid",    "use": "Layered hierarchy — foundation to apex (Maslow, priorities)."},
    "cycle":      {"label": "Cycle",      "use": "Circular loop of 3-6 repeating steps (flywheels, loops)."},
    "diagram":    {"label": "Diagram",    "use": "Conceptual graphic — road, concentric, orbit, venn, gears, quadrant, iceberg, pillars, bullet, swot, gauge, org… (pick a `diagram` kind)."},
    "dashboard":  {"label": "Dashboard",  "use": "Multi-metric scorecard — tiles with value + delta + sparkline + target."},
    "table":      {"label": "Table",      "use": "A styled data grid (columns + rows), editable as a native table."},
    "gantt":      {"label": "Gantt",      "use": "Time-scaled project schedule — task bars + milestone diamonds on a date axis."},
    "split":      {"label": "Split",      "use": "Lead text on the left, visual on the right."},
    "chart":      {"label": "Chart",      "use": "Bar / line / donut / radar data viz."},
    "pricing":    {"label": "Pricing",    "use": "2-3 pricing plans, one featured."},
    "quote":      {"label": "Quote",      "use": "A single pull-quote with attribution."},
    "cta":        {"label": "Call to action", "use": "Closing slide with a button."},
}


class SlideIR(BaseModel):
    """One slide: an archetype + a free-form content dict + speaker notes.

    Content is deliberately a permissive dict (the per-archetype shapes vary a
    lot); structural correctness is enforced by `validate_slide` and the engine,
    not by a rigid model. The envelope (archetype, notes) is strongly typed.
    """
    archetype: str
    content: dict[str, Any] = Field(default_factory=dict)
    notes: str = ""
    # per-slide visual overrides (set by the AI editor): accent, accent2,
    # heading_color, text_color, bg_color, surface_color (hex) and bg
    # (a background effect: circular | gradient | grid | stars | none).
    design: dict[str, Any] = Field(default_factory=dict)
    # media pipeline: placed images (each {src,x,y,w,h,fit,radius,shadow,alt}, bbox
    # as 0..1 fractions of the slide), a full-bleed background image, and a 0..1
    # scrim darkening it for text contrast.
    media: list[dict[str, Any]] = Field(default_factory=list)
    bg_image: str = ""
    bg_scrim: float = 0.0

    @field_validator("archetype")
    @classmethod
    def _known_archetype(cls, v: str) -> str:
        if v not in ARCHETYPES:
            raise ValueError(f"unknown archetype {v!r}; choose from {ARCHETYPES}")
        return v


class BrandPalette(BaseModel):
    """A full brand colour set (mirrors the engine's Palette tokens)."""
    bg: str = "#FFFFFF"
    surface: str = "#F4F6F9"
    surface2: str = "#E9EDF3"
    text: str = "#0F172A"
    muted: str = "#5B6677"
    primary: str = "#2563EB"
    secondary: str = "#0EA5E9"
    border: str = "#DCE2EA"
    dark: bool = False


class BrandKit(BaseModel):
    """A reusable brand identity. When attached to a deck it overrides the
    built-in theme so every slide renders on-brand (Phase 5/B6)."""
    id: str = ""
    name: str = "Brand"
    palette: BrandPalette = Field(default_factory=BrandPalette)
    heading_font: str = "Inter"
    body_font: str = "Inter"
    heading_pptx: str = "Segoe UI Semibold"
    body_pptx: str = "Segoe UI"
    logo_text: str = ""          # short wordmark / initials shown on slides
    source_url: str = ""         # where it was ingested from, if any
    vibrancy: float = 1.0        # decor intensity (mesh gradients) — set by moods
    glow: float = 1.0            # bloom / orb strength — set by moods


class DeckIR(BaseModel):
    """A full deck. The persisted, transferred, versioned unit."""
    version: int = SCHEMA_VERSION
    title: str = "Untitled deck"
    subtitle: str = ""
    author: str = ""
    theme_key: str = "midnight"
    brand: BrandKit | None = None   # when set, overrides theme_key at render time
    slides: list[SlideIR] = Field(default_factory=list)
    sources: list[dict[str, Any]] = Field(default_factory=list)   # research citations [{title,url}]
    format: str = "wide"   # Magic Resize canvas: wide | classic | square | story

    @field_validator("format")
    @classmethod
    def _known_format(cls, v: str) -> str:
        from deckforge.formats import FORMATS
        return v if v in FORMATS else "wide"

    @field_validator("theme_key")
    @classmethod
    def _known_theme(cls, v: str) -> str:
        if v not in list_themes():
            raise ValueError(f"unknown theme {v!r}; choose from {list_themes()}")
        return v

    # ---- engine bridge ----------------------------------------------------
    def to_deck(self) -> EngineDeck:
        """IR → the dataclass deck the renderers consume."""
        return EngineDeck(
            title=self.title,
            subtitle=self.subtitle,
            author=self.author,
            theme_key=self.theme_key,
            sources=[dict(s) for s in (self.sources or [])],
            format=self.format or "wide",
            slides=[EngineSlide(archetype=s.archetype, content=dict(s.content),
                                notes=s.notes, design=dict(s.design or {}),
                                media=[dict(m) for m in (s.media or [])],
                                bg_image=s.bg_image or "", bg_scrim=float(s.bg_scrim or 0))
                    for s in self.slides],
        )

    @classmethod
    def from_deck(cls, deck: EngineDeck) -> "DeckIR":
        """deckforge.Deck → IR (used to import the flagship sample, etc.)."""
        return cls(
            title=deck.title, subtitle=deck.subtitle, author=deck.author,
            theme_key=deck.theme_key,
            sources=[dict(s) for s in (getattr(deck, "sources", []) or [])],
            format=getattr(deck, "format", "wide") or "wide",
            slides=[SlideIR(archetype=s.archetype, content=dict(s.content),
                            notes=getattr(s, "notes", ""),
                            design=dict(getattr(s, "design", {}) or {}),
                            media=[dict(m) for m in (getattr(s, "media", []) or [])],
                            bg_image=getattr(s, "bg_image", "") or "",
                            bg_scrim=float(getattr(s, "bg_scrim", 0) or 0))
                    for s in deck.slides],
        )


def migrate(raw: dict[str, Any]) -> dict[str, Any]:
    """Upgrade an older persisted deck to the current schema version on read.

    No breaking changes yet (v0 → v1 just stamps the version), but the hook
    exists so we never load a deck we can't understand (build-plan failure #20).
    """
    v = raw.get("version", 0)
    if v < 1:
        raw["version"] = 1
    return raw


# ---- structural validation (richer than the engine's anti-pattern pass) -----
# The engine's validate() checks density/contrast on a built Deck. This checks
# the IR is *renderable at all* — required keys per archetype — so the editor
# can warn the moment a slide is malformed, before render.
_REQUIRED: dict[str, list[str]] = {
    "cover": ["title"],
    "section": ["title"],
    "agenda": ["title", "items"],
    "kpi": ["title", "items"],
    "stat": ["value"],
    "bento": ["title", "tiles"],
    "comparison": ["title", "columns", "rows"],
    "process": ["title", "steps"],
    "timeline": ["title", "events"],
    "funnel": ["title", "stages"],
    "pyramid": ["title", "layers"],
    "cycle": ["title", "steps"],
    "diagram": ["title", "diagram", "items"],
    "dashboard": ["title", "tiles"],
    "table": ["title", "columns", "rows"],
    "gantt": ["title", "tasks"],
    "split": ["title", "body"],
    "chart": ["title", "chart"],
    "pricing": ["title", "plans"],
    "quote": ["quote"],
    "cta": ["title"],
}


def validate_slide(slide: SlideIR) -> list[str]:
    """Per-slide structural problems (missing required content keys, etc.)."""
    problems: list[str] = []
    for key in _REQUIRED.get(slide.archetype, []):
        if key not in slide.content or slide.content[key] in (None, "", [], {}):
            problems.append(f"{slide.archetype}: missing required '{key}'")
    if slide.archetype == "chart":
        kind = slide.content.get("chart")
        need = {
            "bar": ["cats", "values"], "line": ["labels", "values"],
            "area": ["labels", "values"], "pie": ["segments"],
            "donut": ["segments"], "radar": ["axes", "series"],
            "scatter": ["points"], "bubble": ["points"],
            "stacked": ["cats", "series"], "stacked100": ["cats", "series"],
            "slope": ["left", "right", "series"], "combo": ["cats", "bars", "line"],
            "waterfall": ["steps"], "tornado": ["cats", "left", "right"],
            "candlestick": ["cats", "ohlc"],
            "heatmap": ["xlabels", "ylabels", "matrix"], "dumbbell": ["items"],
            "lollipop": ["cats", "values"], "marimekko": ["cats", "weights", "series"],
        }.get(kind, [])
        for key in need:
            if key not in slide.content:
                problems.append(f"chart[{kind}]: missing '{key}'")
    if slide.archetype == "diagram":
        kind = slide.content.get("diagram")
        from deckforge.diagrams_html import resolve as _resolve_diagram
        if kind and not _resolve_diagram(str(kind)):
            problems.append(
                f"diagram: unknown kind {kind!r}; choose from {DIAGRAM_KINDS}")
        items = slide.content.get("items")
        if not isinstance(items, list) or not items:
            problems.append("diagram: needs a non-empty 'items' list")
    return problems


def validate_deck_structure(deck: DeckIR) -> list[str]:
    out: list[str] = []
    if not deck.slides:
        out.append("deck has no slides")
    for i, s in enumerate(deck.slides, 1):
        out.extend(f"[slide {i}] {p}" for p in validate_slide(s))
    return out


def slugify(text: str, fallback: str = "deck") -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return s[:48] or fallback
