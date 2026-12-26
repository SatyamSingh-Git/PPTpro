"""
Flagship sample deck: the pitch + build-plan for DeckForge itself.

It doubles as the answer to two asks at once -- it IS the detailed plan for a
best-in-class generator, and it is a deck of the quality that plan produces,
exercising every archetype the engine supports.
"""
from __future__ import annotations

from .schema import Deck, S


def build_deck() -> Deck:
    slides = [
        S("cover",
          kicker="AI Presentation Engine · 2026",
          title="DeckForge",
          subtitle="Generate decks as beautiful as Gamma — and the only engine "
                   "that also exports truly editable PowerPoint.",
          footer="A research-backed architecture & build plan"),

        S("agenda",
          kicker="What's inside",
          title="The plan, end to end",
          items=[
              "The problem with today's AI decks",
              "Where the market leaves gaps",
              "How DeckForge works — one schema, two engines",
              "The design system that guarantees quality",
              "Benchmarks, roadmap & pricing",
          ]),

        S("section", num="01", title="The problem",
          subtitle="AI decks got fast and pretty. They did not get editable."),

        S("kpi",
          kicker="The Gamma export gap (2026 reviews)",
          title="Beautiful on the web. Broken on handoff.",
          items=[
              {"value": "76%", "label": "of Gamma decks exported to PowerPoint need manual cleanup"},
              {"value": "38%", "label": "of Gamma support threads on Reddit are about broken exports"},
              {"value": "2.0★", "label": "Trustpilot rating — export fidelity is the top complaint"},
          ],
          caption="Sources: aggregated 2026 Gamma reviews (slidegmm.ai), Reddit complaint analysis."),

        S("comparison",
          kicker="Market landscape",
          title="Nobody yet pairs Gamma's speed with real editability",
          columns=["", "DeckForge", "Gamma", "Beautiful.ai", "Pitch"],
          highlight=1,
          rows=[
              ["Editable native PPTX", True, False, True, "Partial"],
              ["Agency-tier visual design", True, True, "Dated", "Good"],
              ["Brand-kit enforcement", True, "Pro only", True, True],
              ["One-prompt speed", True, True, "Slow", "Medium"],
              ["Offline / self-hostable", True, False, False, False],
              ["Transparent pricing", True, "Credits", True, "Credits"],
          ]),

        S("section", num="02", title="The opportunity",
          subtitle="Six gaps a new entrant can own — ranked by impact."),

        S("bento",
          kicker="Where to win",
          title="Six gaps to exploit",
          cols=3,
          tiles=[
              {"icon": "layers", "title": "Truly editable PPTX",
               "body": "Native shapes, text and charts — not flattened images. The single most-requested unmet need."},
              {"icon": "shield", "title": "Brand-kit enforcement",
               "body": "Lock palette, fonts, logo and spacing on every slide — free, not paywalled."},
              {"icon": "wand", "title": "Kill the generic look",
               "body": "Wide layout diversity and treated visuals so decks don't read as AI-made."},
              {"icon": "target", "title": "Scoped, predictable edits",
               "body": "Editing one slide never silently rewrites the others."},
              {"icon": "bar", "title": "Live data & real charts",
               "body": "Editable native charts bound to CSV / Sheets, not static pictures."},
              {"icon": "globe", "title": "Transparent pricing",
               "body": "Monthly credits that roll over, no aggressive watermark."},
          ]),

        S("section", num="03", title="How DeckForge works",
          subtitle="One content schema feeds two independent render engines."),

        S("split",
          kicker="Architecture",
          title="One schema, many formats",
          body=[
              "A single typed Slide-JSON describes intent, never pixels.",
              "The HTML/CSS engine renders agency-tier beauty → web + PDF.",
              "The python-pptx engine renders the same intent → editable .pptx.",
              "Add renderers later without touching generation logic.",
          ],
          visual={"kind": "stack", "items": [
              {"icon": "code", "title": "Slide JSON schema", "sub": "Typed intent, theme tokens, archetypes", "tag": "SOURCE"},
              {"icon": "palette", "title": "HTML / CSS engine", "sub": "Mesh, glass, bento → PDF & web", "tag": "BEAUTY"},
              {"icon": "layers", "title": "python-pptx engine", "sub": "Native shapes & charts → .pptx", "tag": "EDITABLE"},
          ]}),

        S("process",
          kicker="Generation pipeline",
          title="Prompt to deck in five stages",
          steps=[
              {"title": "Outline", "body": "LLM proposes an editable section outline first."},
              {"title": "Draft content", "body": "Per-slide copy under strict density limits."},
              {"title": "Select layout", "body": "Map each idea to one of 18 archetypes."},
              {"title": "Theme + validate", "body": "Apply tokens; run the anti-pattern checker."},
              {"title": "Render ×N", "body": "Emit HTML, PDF and editable PPTX together."},
          ]),

        S("bento",
          kicker="Quality is not luck",
          title="The design engine encodes the rules",
          cols=3,
          tiles=[
              {"icon": "type", "title": "Modular type scale",
               "body": "Major-third / perfect-fourth scale; live-deck-safe sizes."},
              {"icon": "palette", "title": "8 curated palettes",
               "body": "60-30-10, each with bg / surface / text / muted / accents."},
              {"icon": "grid", "title": "12-column grid",
               "body": "8/4pt spacing scale, 0.6in safe margins, snap-to-grid."},
              {"icon": "gauge", "title": "WCAG contrast guard",
               "body": "Every text/bg pair checked ≥ 4.5:1 before render."},
              {"icon": "layers", "title": "18 slide archetypes",
               "body": "Cover, stat, bento, comparison, timeline, chart, pricing…"},
              {"icon": "shield", "title": "Anti-pattern detector",
               "body": "Flags overflow, >6 bullets, font/colour sprawl."},
          ]),

        S("chart",
          kicker="Quality benchmark",
          title="Matching Gamma on design, beating it on the rest",
          chart="radar",
          axes=["Design", "Editability", "Brand", "Speed", "Data-viz", "Offline"],
          vmax=10,
          series=[
              {"name": "DeckForge", "values": [9, 10, 9, 9, 8, 10], "color": "#7C5CFF"},
              {"name": "Gamma", "values": [9, 3, 4, 10, 5, 2], "color": "#22D3EE"},
              {"name": "Beautiful.ai", "values": [7, 8, 8, 5, 6, 2], "color": "#F472B6"},
          ],
          caption="Directional scoring from 2026 reviews; editability & offline are the decisive axes."),

        S("chart",
          kicker="The decisive metric",
          title="Editability after PowerPoint export",
          chart="bar",
          cats=["DeckForge", "Beautiful.ai", "Pitch", "Gamma"],
          values=[98, 90, 70, 24],
          fmt="0",
          caption="Illustrative editability score (higher = less manual cleanup). "
                  "Gamma reflects ~76% of exports needing rework in 2026 reviews."),

        S("section", num="04", title="Plan, roadmap & pricing",
          subtitle="What ships now, what comes next, and how it's priced."),

        S("process",
          kicker="Roadmap",
          title="From engine to platform",
          steps=[
              {"title": "Now", "body": "Schema + HTML/PDF + editable PPTX engine."},
              {"title": "Next", "body": "Brand kits, logo lock, custom palettes."},
              {"title": "Then", "body": "Live data: CSV/Sheets-bound native charts."},
              {"title": "Later", "body": "Real-time collaboration & versioning."},
          ]),

        S("pricing",
          kicker="Transparent pricing",
          title="No lifetime-credit games",
          plans=[
              {"name": "Free", "price": "$0", "period": "/ forever",
               "features": ["50 decks / month", "All 8 themes", "PDF + web export", "Watermark-free"],
               "cta": "Start free"},
              {"name": "Pro", "price": "$12", "period": "/ month", "featured": True,
               "features": ["Unlimited decks", "Editable PPTX export", "Brand kit & logo lock",
                            "Live-data charts", "Priority generation"],
               "cta": "Go Pro"},
              {"name": "Team", "price": "$29", "period": "/ user · mo",
               "features": ["Everything in Pro", "Shared brand library", "Collaboration & roles",
                            "SSO & audit log", "Self-host option"],
               "cta": "Contact sales"},
          ]),

        S("quote",
          quote="Gamma proved people want decks in seconds. The next winner pairs "
                "that speed with output you can actually open, edit and ship.",
          attribution="— The thesis behind DeckForge"),

        S("cta",
          kicker="The takeaway",
          title="Gamma-grade design.\nPowerPoint-grade editability.",
          subtitle="One schema. A web-first beauty engine and a native-PPTX engine. "
                   "That is how you beat the category leader.",
          button="Generate your deck  →"),
    ]
    return Deck(
        title="DeckForge — Beat Gamma",
        theme_key="midnight",
        slides=slides,
        subtitle="AI presentation engine",
        author="DeckForge",
    )
