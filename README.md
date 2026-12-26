# DeckForge

An AI presentation studio that generates decks as polished as Gamma — and is the
only engine that also exports **truly editable** PowerPoint (native shapes, text
and charts, never flattened images).

One typed **Intent IR** (`Slide-JSON`) feeds two renderers: an HTML/CSS engine
(web + PDF beauty) and a `python-pptx` engine (editable `.pptx`). The web studio
lets you generate, edit in three synced views, and export — all in the browser.

See `BUILD_PLAN.md` for the full architecture and roadmap, `MOAT.md` for the
strategy, and `PLAN.md` for the render engine that shipped first.

## Run it

```bash
python run.py            # → http://127.0.0.1:8000
```

That's it — no other infrastructure required. Decks persist as JSON under
`server/data/` (nothing is written outside this folder).

### Optional: AI generation (DeepSeek)
The generator works out of the box with a built-in deterministic engine. For
AI-quality decks, add an API key — copy `.env.example` to `.env` (same folder)
and fill it in:

```ini
DEEPSEEK_API_KEY=sk-your-deepseek-key-here
DECKFORGE_MODEL=deepseek-chat        # set to the exact model id your plan exposes
```

Then just `python run.py` — the key is loaded automatically from `.env` (nothing
leaves this folder). The top-bar badge shows the active engine and model
(**Built-in AI** vs **DeepSeek · <model>**).

**Providers:** DeepSeek is the default (cheap, OpenAI-compatible). The router
also supports Anthropic (`ANTHROPIC_API_KEY`) and you can force one with
`DECKFORGE_PROVIDER=deepseek|anthropic|deterministic`. If a key or model id is
wrong, generation falls back to the built-in engine rather than failing.

## Using the studio

1. **Generate** — describe a deck in the left panel, pick an audience, hit
   Generate. A full, editable deck appears.
2. **Edit** — three synced views on the right:
   - **Slide** — a form editor tailored to each archetype (cover, KPI, bento,
     chart, comparison, pricing, …).
   - **Outline** — the deck's structure; click to jump.
   - **IR / JSON** — the raw Intent IR; edit and *Apply* for full control.
   Every change re-renders the live preview through the same engine that exports.
3. **Theme** — switch among 8 curated themes; the whole deck restyles instantly.
4. **Check** — opens the **Quality panel**: an overall score, per-dimension
   scores (narrative / design / data / density / accessibility), and located
   findings you can click to jump to the slide. Hit **Auto-fix** to apply
   mechanical repairs (normalize chart number formats, convert text chart values
   to numbers, clamp bento spans, square up comparison rows); if a provider is
   set you can also let it **rewrite weak titles into action titles**.
5. **Brand · Data** — the trust layer:
   - **Brand kits** — extract a brand's DNA from any public URL: DeckForge
     **screenshots the site and reads the real brand colours with a vision model**
     (set `OPENROUTER_API_KEY`), falling back to screenshot pixel-analysis, then
     CSS scraping. Tweak the extracted swatches (editable colour pickers + fonts),
     then **apply** and the whole deck re-renders on-brand in *both* HTML and
     editable PPTX. Save/reuse brands.
   - **Data binding** — upload a CSV, then **bind a chart** to columns (with
     sum/mean/count aggregation). The chart's numbers are **computed from your
     data, never authored by the model**, and a `Source:` citation is added
     automatically. Same data → same numbers.
6. **Transform** — one deck → coherent derivatives via AI: **translate**,
   **retarget audience**, **change tone**, **make concise**, **expand**. Pure
   IR→IR; a transform can never corrupt the deck (it validates and falls back).
7. **Coach & Present** — generate **speaker notes**, prep **Q&A + objections**,
   **simulate an audience** ("how a skeptical CFO reads this"), and **Present**
   full-screen (speaker notes, timer, slide counter, arrow-key nav).
8. **Import** — bring existing material in: a **`.pptx`** (round-trips to editable
   IR), a **web page (URL)**, or **pasted text** → a structured deck.
9. **History** — every save is snapshotted; open **History** to restore any
   previous version.
10. **Export** — editable `.pptx`, `.pdf` (needs Chrome/Edge installed), or a
    self-contained `.html`.

## Architecture (what's built so far)

```
web/                 single-page studio (no build step)
  index.html · styles.css · app.js · forms.js
server/              FastAPI service
  app.py             HTTP API + static host
  config.py          loads .env (API keys) — stays inside e:\PPT
  ir.py              the versioned Intent IR (Phase 0 keystone) + brand models + validation
  orchestrator.py    prompt → deck (provider router: DeepSeek / Anthropic / deterministic)
  critics.py         the quality loop (Phase 4): critic panel + auto-repair
  branding.py        brand kits + brand-DNA URL ingestion (screenshot+vision) (Phase 5)
  databind.py        CSV datasets + chart data binding (computed numbers) (Phase 5)
  transforms.py      IR→IR transforms: translate/retarget/tone/compress/expand (Phase 7)
  importer.py        PPTX / URL / text → IR (Phase 3)
  coach.py           speaker notes · Q&A prep · audience simulation (Phase 8)
  store.py           JSON deck persistence + version history (Phase 6)
  export.py          HTML / editable-PPTX / PDF (pipeline: bind data → brand → repair → render)
deckforge/           the render core (schema · theme · html_render · pptx_render)
run.py               launcher
```

This implements **Phases 0–8** of `BUILD_PLAN.md`: IR + render service (0),
web editor (1), AI generation (2), import/round-trip (3), the quality loop (4),
brand kits + data binding (5), version history (6 — lite, in place of realtime
CRDT collab), IR transforms (7), and delivery/coaching + present mode (8).
Remaining: realtime multiplayer (6 full), ecosystem/integrations (9), and
enterprise/SSO/scale (10). Deferred polish is tracked in `BACKLOG.md`.
