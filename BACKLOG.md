# DeckForge — Backlog (deferred improvements)

Things we've decided to do **later** (after the tool is live), captured so they
aren't lost. Newest at top.

---

## B-3 · Brand-extract progress bar not visible in browser
**Status:** open — deferred. **Found:** 2026-05-30.

The staged progress bar (`startProgress` in `web/app.js`, rendered into
`#bdProgress`) does not appear when the user clicks "Extract palette + fonts",
even after adding `Cache-Control: no-cache` headers (`app.py` middleware) and a
one-time hard-refresh. Backend ingest works (verified, ~29s). Suspects to check:
- Is the latest `app.js` actually loading? (add a visible `console.log("app vN")`
  on boot and confirm in DevTools.)
- Is `doIngest` even firing? (the onclick closure `()=>doIngest(url.value)`).
- Is `$("#bdProgress")` present at click time, or did a re-render remove it?
- Any JS exception before `startProgress` (check DevTools console).
- Could switch to a true **SSE streaming** `/api/brands/ingest` that emits real
  stage events ("screenshot done", "vision started") instead of a simulated bar.
**Workaround for now:** extraction still works; it just looks like nothing is
happening for ~25-30s.

---

## B-2 · Investigate `₹`/`·` mojibake in a generated deck
**Status:** open — not reproduced in the core render path. **Found:** 2026-05-29.

A DeepSeek-generated deck showed `₹` as `â¹` and `·` as `Â·` (classic UTF-8
double-encoding). **Our core `render_html` + `export_html` produces correct
UTF-8** (verified — `\xe2\x82\xb9` present, no mojibake), so the corruption is
*not* in the render core. Already hardened `/api/export/html` with
`charset=utf-8`. Remaining suspects to check when it recurs:
- the DeepSeek response decode path (`_call_deepseek` uses `.decode("utf-8")` —
  confirm DeepSeek isn't returning pre-mangled text),
- the browser Blob download in `app.js` (`doExport`) writing the file,
- how the file was opened/served outside the app.
**Repro need:** capture the raw bytes of a freshly DeepSeek-generated deck's
`title`/`footer` straight from `/api/generate` and check for `\xc3\xa2`.

---

## B-1 · Make the built-in (deterministic) generator noticeably smarter
**Status:** deferred — revisit during the post-launch "improvements" pass.
**Requested:** 2026-05-29.

**What:** The no-LLM fallback generator in
[`server/orchestrator.py`](server/orchestrator.py) (`_generate_deterministic`)
currently builds a fixed narrative arc from keyword extraction. It always works
and is free/instant, but it doesn't really *understand* the topic and reuses the
same layout sequence every time.

**Make it smarter (without an LLM):**
- **Better topic understanding** — lightweight NLP on the prompt: detect intent
  (pitch / report / training / proposal / QBR), pull named entities, numbers and
  comparisons, and a domain (fintech, health, devtools…). Use that to choose
  content, not just keywords.
- **More varied layouts** — a small library of *narrative templates* (e.g.
  Problem→Solution→Proof→Ask, SCQA, What/So-What/Now-What, market-map) chosen by
  detected intent, plus randomized-but-coherent archetype selection so two
  different prompts don't produce the same skeleton.
- **Smarter archetype mapping** — rules like "two options mentioned → comparison",
  "a percentage in the prompt → stat", "steps/phases → process", "list of
  features → bento", "pricing/tiers → pricing".
- **Content quality** — vary kicker/title phrasing; generate plausible (clearly
  labelled "illustrative") chart data shaped to the topic; better quote lines.
- **Keep the guarantees:** still deterministic-by-default (same input → same deck),
  still always structurally valid, still zero-dependency.

**Why deferred:** the DeepSeek LLM path now covers high-quality generation; the
deterministic engine is the free/offline fallback, so polishing it is a
nice-to-have we do once the core product is live and we're iterating on quality.

**Where to start:** `_topic()`, `_keywords()` and `_generate_deterministic()` in
`server/orchestrator.py`. Consider a new `server/templates.py` for the narrative
templates and archetype-selection rules.
