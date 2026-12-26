# Architecture

DeckForge separates what a slide says from how it is drawn. Everything that
creates or changes a deck works on one typed JSON document, and two renderers turn
that document into output.

## The deck model

The Intent IR is defined with Pydantic in [`server/ir.py`](../server/ir.py).

- A **deck** has a title, theme, optional brand kit, format and list of slides.
- A **slide** has an *archetype* (one of 21 layouts), a `content` object whose fields depend on the archetype, and optional notes, design overrides and media.

A minimal deck looks like this:

```json
{
  "title": "Quarterly review",
  "theme_key": "midnight",
  "slides": [
    {
      "archetype": "chart",
      "content": {
        "title": "Revenue grew every quarter",
        "chart": "bar",
        "cats": ["Q1", "Q2", "Q3"],
        "values": [12, 15, 21]
      }
    }
  ]
}
```

Each deck carries a schema version, and older decks are upgraded when they are read.

## Generation

1. **Provider choice.** [`orchestrator.py`](../server/orchestrator.py) picks the configured AI provider, or the built-in generator if there isn't one.
2. **Research (optional).** [`research.py`](../server/research.py) gathers sources and condenses them into a brief with citations.
3. **Plan.** In [`agents.py`](../server/agents.py), an architect step turns the prompt into an outline, which you can edit before continuing.
4. **Write.** Writer steps fill in the slides in parallel. Each result is checked against its layout's schema and length limits, and failures are sent back for a rewrite.
5. **Assemble.** The slides become one deck, mechanical problems are repaired and the structure is validated.

A slide that can't be written falls back on its own, so one failure doesn't lose the deck.

## Rendering and export

[`server/export.py`](../server/export.py) prepares every deck the same way before rendering:

1. Compute chart values from bound datasets.
2. Apply brand colours.
3. Repair mechanical issues such as number formats and uneven table rows.
4. Resolve the theme.

The result goes to one of two renderers in `deckforge/`:

| Renderer | Output | Approach |
|---|---|---|
| `html_render.py` | Preview, HTML, microsite, PDF | HTML, CSS and inline SVG. PDF is printed by headless Chrome or Edge |
| `pptx_render.py` | `.pptx` | Native text, shapes, tables and charts through `python-pptx` |

Diagrams follow the same split, in `diagrams_html.py` and `diagrams_pptx.py`.
Pictures you add to a slide stay as replaceable pictures.

## Server modules

| Module | Responsibility |
|---|---|
| `app.py` | HTTP API and static files |
| `ir.py` | Deck model, validation and migration |
| `orchestrator.py`, `agents.py` | Provider routing and generation |
| `critics.py` | Quality checks and automatic repair |
| `importer.py` | PowerPoint, URL and text import |
| `deck_templates.py` | Reusable templates from existing decks |
| `branding.py`, `palette_gen.py` | Brand kits and generated themes |
| `databind.py` | Datasets and chart binding |
| `transforms.py` | Translate, change tone or audience, shorten, expand |
| `coach.py`, `docx_export.py` | Speaker notes, Q&A preparation and Word reports |
| `research.py` | Web research and citations |
| `imagegen.py`, `stock.py`, `assets.py`, `icons.py` | Images and icons |
| `store.py` | Saved decks and version history |

## Storage

Decks, versions, datasets, brands, images and exports are files under
`server/data/`. There is no database. Deck files are written to a temporary file
and swapped into place, so an interrupted save can't corrupt a deck. A revision
number stops one browser tab from silently overwriting another. Up to 30 versions
are kept per deck.

## Web studio

`web/` is a single-page app in plain JavaScript with no build step. `app.js` holds
the studio and `forms.js` describes the editing form for each layout. The canvas
shows the server's HTML render, so the preview matches the HTML and PDF export.
