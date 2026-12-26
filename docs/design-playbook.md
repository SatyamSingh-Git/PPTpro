# Design playbook

The design rules behind generated slides. Distilled (in our own words) from established presentation +
UI design canon — Refactoring UI, Slidedocs, Presentation Zen, Swiss/editorial
typography, and the UI/UX Pro Max skill's style taxonomy (MIT, nextlevelbuilder).
This is the source of truth for the prompt snippets in `server/agents.py` and the
design rules the `design` critic enforces in `server/critics.py`.

A deck is "world-class" when it is **clear, composed, and confident** — one idea
per slide, a strong visual hierarchy, restrained color, generous whitespace, and a
consistent system carried across every slide.

---

## 1. One idea per slide (density)
- Each slide makes **one claim** — the title states it, the body proves it.
- **Word budgets** (hard caps, fewer is better):
  - cover/section/cta/quote: a headline, not a paragraph.
  - bento tile / kpi / process step / timeline event: ≤ 12 words of body.
  - split / agenda: ≤ 6 bullets, each ≤ 12 words.
  - A slide should be grasped in ~3 seconds (the "glance test").
- If a slide needs more, **split it**. Never shrink type to fit more text.

## 2. Hierarchy before decoration
- Establish hierarchy with **size → weight → spacing → color**, in that order.
- Exactly **one focal point** per slide (the title or the hero number/visual).
- Design it in grayscale first; if the hierarchy reads without color, color is a
  bonus, not a crutch.

## 3. Color discipline
- **≤ 3 colors doing real work** per deck: one background family, one text, one
  accent (+ a second accent only for gradients/contrast).
- Color carries **meaning**, not decoration: accent = the thing to look at;
  green/red only for good/bad.
- Per-slide color overrides must **harmonize with the theme** — stay within its
  saturation/lightness family; never drop a neon onto a muted, editorial theme.
- Dark variants are **desaturated and lighter**, never a literal invert.

## 4. Typography
- One heading personality + one body personality (a curated pairing).
- Consistent **type scale**; headings tight (`letter-spacing` slightly negative),
  body line-height 1.4–1.6, measure ~45–70 characters.
- Weight = hierarchy: 700–800 headings, 500 labels/kickers, 400 body.
- Tabular figures for data; prefer wrapping over truncation.

## 5. Composition & whitespace
- **Whitespace is intentional**, not leftover — let the focal point breathe.
- Align to a grid; use the rule of thirds and deliberate asymmetry over dead-center
  everything. A confident off-center title beats a timid centered one.
- Consistent margins and a steady vertical rhythm across slides.

## 6. Match the visual to the idea (style-fit)
- Pick the archetype/diagram that the idea *is*, never a default list:
  journey→road/timeline, structure→pyramid/org/concentric, relationship→venn/quadrant,
  flow→process/cycle/funnel, magnitude→stat/kpi/chart, ecosystem→orbit/cluster.
- Pick the **theme** for the audience & tone: executive/finance → restrained
  corporate (navy/slate, flat/editorial); creative/consumer → vivid (glow/neon/wash);
  luxury → dark + a single warm accent; report → minimal + grid.
- **Vary** the rhythm across the deck — never the same archetype twice in a row;
  alternate dense and breathing slides; use a section divider before each part.

## 7. Visual rhythm across the deck
- A deck is a sequence, not a pile of slides: open strong (cover), pace with
  section dividers, peak on the key stat/visual, close with a clear CTA.
- Reuse the same accent, type, and spacing system on every slide — consistency is
  what makes it feel *designed*.

## 8. Charts & data (see also the chart guide)
- Match chart to intent: trend→line/area, compare→bar, part-to-whole→pie/donut
  (≤5 slices), change→slope, running total→waterfall, correlation→scatter.
- Label axes with units; mute gridlines; emphasize the takeaway, not the chrome.
- Round, clearly-illustrative numbers unless bound to real data.

## 9. Accessibility is a floor, not a feature
- Body text contrast ≥ 4.5:1; accent vs background ≥ 3:1 (the theme system gates this).
- Never rely on color alone — pair it with text/icon/position.
