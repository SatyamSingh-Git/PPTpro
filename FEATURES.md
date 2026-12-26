# DeckForge — Feature Guide

The complete capability map, kept current. (Roadmap & history: `ROADMAP.md` · design canon: `PLAYBOOK.md`.)

**The moat:** one typed Intent-IR → two renderers — pixel-perfect HTML (prints to PDF) **and a fully-editable
native .pptx** (nothing flattened, every chart/shape/table stays a real PowerPoint object). Everything below
flows through that pipe.

---

## Creating a deck

| Way | How | Notes |
|---|---|---|
| **Prompt → deck** | Home: describe it → Generate | Audience, detail (concise/standard/comprehensive), slide count; live **streamed progress** (real stages, per-slide "Writing 7/12 — …") |
| **Content review (default)** | Click Generate → review gate | **On by default** (uncheck "Review content first" to one-shot). After Generate, a Gamma-style modal shows **every slide's title + the bullet points it will cover** — edit any of it, change the layout, add/reorder/remove slides — then **Generate** writes the deck (or **Cancel**). Nothing is written until you accept; the cheap architect plan steers the expensive writers. |
| **Research the web** | Toggle **Research the web** | Keyless DuckDuckGo+Wikipedia (or Tavily/Brave/Serper/Bing keys); cites `Source: [n]`, builds a References slide. **Deep mode** = DeepSeek drives the search itself. **Generate from web** writes a cited brief into your prompt box first |
| **AI: deck from anything** | Home button | Paste a URL, job posting, README, report or notes — type is detected, deck is faithful + cited |
| **Import** | PPTX / URL / text | PPTX round-trip with optional "Restructure with AI"; re-export stays editable |
| **Templates** | "Start from a template" | 5 curated starter decks |
| **Template from your deck** | Upload a .pptx → reusable template | python-pptx reads exact colours/fonts/text; **vision** classifies each slide's layout → nearest archetype; anonymised field schema (max-lengths tuned to observed text). **Apply** regenerates a fresh, on-brand, fully-editable deck on the template's structure — works across both renderers + every format |
| **Blank** | Blank deck | 21 archetypes to build by hand |

## Editing

- **On-canvas direct editing** — click ANY text on the slide preview and type; Enter commits, Esc cancels.
  Edits go straight into the deck model (so they export to editable PPTX). Placed images get **drag-move +
  corner-resize handles** with a delete button.
- **Properties panel** — every field of every archetype, with drag-reorder rows, markdown-list paste,
  Excel/Sheets paste into tables, icon pickers, chart-type-aware data editors.
- **Edit with AI** (per slide / selection / all): free-text instructions, content AND design.
- **Copilot** (AI panel) — multi-step deck commands in one line: *"move pricing before the demo, add a
  competitors slide after 4, make the intro punchier"*. One parse call; structural ops are free.
- **3 variations** (Properties) — three AI takes on the current slide (punchier / more visual / new angle)
  with live previews; pick one.
- **Morph** (Properties) — re-map a slide's content onto any other archetype ("show this as a timeline").
- **Per-slide Fix button** (toolbar, amber) — appears only on slides with issues; mechanical repairs + one
  targeted AI rewrite; keep/undo bar with before→after score.
- **Slides**: drag-reorder in filmstrip, right-click context menu, cut/copy/paste across decks
  (Ctrl+D/X/C/V), Ctrl+←/→ reorder, Del delete.
- **Undo/redo** across everything (Ctrl+Z / Ctrl+Shift+Z); named restore points + version history.
- Press **?** for the full shortcut cheatsheet.

## Design

- **76 themes** (light/dark × minimal/corporate/tech/bold/elegant/creative) — press **← →** in the gallery
  to try them live on your deck.
- **Theme from a seed colour** — give one brand hex → a complete palette (OKLCH colour maths, **WCAG-guaranteed**
  text/muted contrast by construction, a 10-colour chart ramp) with zero LLM/network; **Shuffle** = a fresh
  random-but-tasteful accessible theme. Charts auto-recolour to the generated ramp.
- **Brand Studio** — "Customize this theme" opens live colour/font pickers; or extract a brand from a
  **website URL** (screenshot + vision/pixel palette) or an **uploaded logo image**.
- **Whole-deck restyle** — one instruction restyles every slide.
- **Design-director critic** + design playbook baked into generation (taste, hierarchy, colour discipline).
- **Magic Resize** — one deck → 16:9 / 4:3 / square 1:1 / story 9:16 (PPTX honours 16:9+4:3).

## Visuals & data

- 21 archetypes · **28 diagram kinds** (hub, orbit, venn, quadrant, iceberg, gears, swot, org, gauge…) ·
  **19 chart types** (incl. waterfall, tornado, marimekko, heatmap, candlestick, combo w/ secondary axis).
- **Perceptual heatmaps & gauges** — a cold→hot colormap (inferno/magma-style, dark+light variants) colours
  heatmap cells and the gauge arc by intensity, so a high reading *glows hot* and a low one stays cool —
  rendered natively in both renderers (never rasterized). Tiny bar/lollipop values floor to a visible nub.
- **Live data binding** — bind charts to CSV/JSON/HTML-table/Google-Sheets URLs; Refresh re-pulls; preview
  = export; bound data lands as a **native editable PPTX chart**.
- **Media** — backgrounds (with scrim) + placed images via Upload / URL / Stock (Unsplash/Pexels/Iconify) /
  **AI generate** (provider & model swappable); **"Suggest images"** = 3 AI art directions per slide.
  All images stay replaceable PPTX pictures.
- **Icons** — a 63-glyph offline line-icon set with **semantic search**: any free-text concept ("growth",
  "security", "revenue") resolves to the best glyph (offline lexical by default; opt-in MiniLM embeddings via
  `DECKFORGE_ICON_EMBED=1`). Unknown/AI-chosen names map to a sensible icon instead of a placeholder.

## Quality & trust

- **7-dimension critic panel** (Review): narrative, design, data, density, accessibility, **fact-check**,
  **fit** — deterministic, free, always-on; per-slide scores; filmstrip issue dots.
- **AI Deck Doctor** — one click: full checkup + every repair, then a **before/after split-view diff** per
  changed slide; apply only what you like.
- **Fallback transparency** — if the AI fails mid-generation you get an amber banner (never a silently
  generic deck); per-slide writer failures are counted and reported.
- **Coach** — speaker notes generation, Q&A/objection prep, audience simulation (exports to Word/PDF).

## Presenting & sharing

- **Present mode** — full-screen, keyboard nav, notes drawer, timer.
  - **N** = presenter view (second window: notes, big timer, next-slide preview; arrows work from either window).
  - **T** = cycle slide transitions (none / fade / slide / zoom).
  - **B** = swap to the dark/light twin theme (e.g. bright room), restored on exit.
- **Exports**: editable **.pptx** · **PDF** · plain **HTML** · **Interactive microsite** — one
  self-contained share.html with slide nav, progress bar, fullscreen, keyboard + touch swipe.
- **Transforms**: translate (14 languages), tone, compress/expand (with target count), retarget — incl.
  **one-click persona chips** (Investors / Executives / Engineers / Customers / Students).

## For developers

- `python run.py` (`--port N`, `--reload` or `DECKFORGE_RELOAD=1`; auto-falls to the next free port and
  names the PID squatting on yours).
- FastAPI backend (`server/app.py`) — notable endpoints: `/api/generate` (+`/outline`, `/stream` SSE,
  `/from-source`), `/api/copilot`, `/api/slide/variations`, `/api/fix-slide`, `/api/render/slot`
  (incremental preview), `/api/export/{pptx|pdf|html|microsite}`, `/api/brands/from-logo`,
  `/api/images/{search|generate|suggest}`, `/api/datasets/*` (binding), `/api/critique`, `/api/repair`,
  `/api/themes/{generate|shuffle}` (seed→theme), `/api/icons/search`, `/api/providers` (+ Ollama
  `models`/`pull`), `/api/deck-templates/*` (from-pptx / list / apply).
- **Visual regression harness**: `python tools/visreg.py run` (84 baseline screenshots: 21 archetypes ×
  4 formats; `--baseline` to re-baseline after intentional visual changes).
- Atomic JSON store with optimistic concurrency (multi-tab safe); SSRF-guarded fetching everywhere.
- **BYO-provider LLM router** — DeepSeek (default), OpenAI, OpenRouter, Groq, Together, Mistral, Fireworks,
  xAI, **Ollama / LM Studio** (local), or any custom OpenAI-compatible endpoint, plus Anthropic; one uniform
  call path. Force with `DECKFORGE_PROVIDER`; per-provider `<PROV>_API_KEY` / `<PROV>_BASE_URL` /
  `<PROV>_MODEL` overrides. Vision auto-routes to a vision-capable provider (or OpenRouter).
- **Self-correcting generation/edits** — every AI-written slide is validated against its archetype schema
  **and** length/overflow caps; failures (incl. placeholder/"I will…" text) are fed back for an automatic
  re-write, keeping the best valid result rather than falling back.
