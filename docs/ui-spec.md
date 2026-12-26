# UI specification

*The original design brief for the studio, kept for reference. The shipped interface may differ.
The matching mockups are in [`UI/`](../UI/).*

> **Why this redesign:** today every capability (generate, import, theme, brand,
> data, quality, transform, coach, present, history, export, save) is a top-level
> control on a single screen → cluttered. This spec reorganizes the same features
> into a clean information architecture using **progressive disclosure**: a Home
> screen separate from the Editor, and in the Editor a thin left "tools" rail
> where each icon opens **one contextual panel at a time**. Nothing is lost —
> every existing feature has a defined home below.

---

## 1. Design principles
1. **One job per surface.** The canvas shows the deck; the right panel shows the
   *selected slide's* properties; the left rail shows *one* tool at a time.
2. **Progressive disclosure.** Advanced tools (brand, data, transforms, coach)
   live behind a single rail icon each — not all visible at once.
3. **WYSIWYG.** The canvas is the real render engine; what you see = the export.
4. **Calm default, power on demand.** A first-time user sees: create → edit →
   present/export. Power tools are one click away, never in the way.
5. **Desktop-first.** The canvas is a fixed 16:9 stage; panels flank it.

---

## 2. Information architecture (screens)

```
┌─ HOME ──────────────────────────────────────────────┐
│  Create (prompt → deck)  ·  Import  ·  Deck library  │
└──────────────────────────────────────────────────────┘
        │  open / create
        ▼
┌─ EDITOR ────────────────────────────────────────────┐
│  Top bar · Left tools rail · Canvas · Right inspector│
└──────────────────────────────────────────────────────┘
        │  Present
        ▼
┌─ PRESENT (fullscreen) ──────────────────────────────┐
│  Slide · speaker notes · timer · nav                 │
└──────────────────────────────────────────────────────┘
```

Three screens only: **Home**, **Editor**, **Present**.

---

## 3. HOME screen

**Purpose:** create or open a deck. Replaces today's left-rail clutter.

```
┌───────────────────────────────────────────────────────────────┐
│  ◆ DeckForge                                   [engine badge] ◎ │  ← slim header
├───────────────────────────────────────────────────────────────┤
│                                                               │
│   ┌─────────────────────────────────────────────────────┐    │
│   │  Describe your deck…                                 │    │  ← hero prompt
│   │  [ textarea, 3 lines ]                               │    │
│   │  Audience ▾   Detail ▾   Slides [auto]   [Generate →]│    │
│   └─────────────────────────────────────────────────────┘    │
│      or  [ + Blank ]   [ ↑ Import PPTX ]  [ ⌘ From URL ]  [ ¶ From text ] │
│                                                               │
│   Your decks                                    [grid/list ▾] │
│   ┌──────┐ ┌──────┐ ┌──────┐ ┌──────┐                        │
│   │thumb │ │thumb │ │thumb │ │thumb │   ← deck cards          │
│   │Title │ │Title │ │Title │ │Title │                        │
│   │2d ago│ │…     │ │…     │ │…     │                        │
│   └──────┘ └──────┘ └──────┘ └──────┘                        │
└───────────────────────────────────────────────────────────────┘
```

**Components**
- **Hero prompt** (the primary action): big textarea + a single row of compact
  selects — **Audience**, **Detail** (Less / Medium / Detailed), **Slides**
  (number, blank = auto) — and a primary **Generate** button.
- **Secondary create row:** Blank · Import PPTX (file) · From URL · From text.
- **Deck library:** responsive grid of cards. Card = live thumbnail (first slide),
  title, "edited N ago", slide count; hover → ⋯ menu (Open, Duplicate, Rename,
  Delete). Empty state: friendly illustration + "Generate your first deck."

**States the designer should mock:** empty library; generating (the hero shows a
**progress bar** with staged labels — "Planning… / Writing slides… / Polishing…");
import-in-progress; error toast.

---

## 4. EDITOR screen

```
┌──────────────────────────────────────────────────────────────────────────┐
│ ◆  ‹ Home   |   Deck title ⌄   • Saved        [▶ Present] [Share/Export ▾] ◎ │  Top bar (48px)
├────┬───────────────────────────────────────────────────────────┬─────────┤
│    │                                                           │         │
│ T  │                                                           │  RIGHT  │
│ O  │                  ┌─────────────────────┐                  │  INSPEC-│
│ O  │                  │                     │                  │  TOR    │
│ L  │                  │     CANVAS  16:9     │                  │ (slide  │
│ S  │                  │   (current slide)   │                  │ props)  │
│    │                  │                     │                  │         │
│ R  │                  └─────────────────────┘                  │         │
│ A  │              ‹  03 / 14  ›   [+ slide] [layout] [⧉] [🗑]   │         │
│ I  │                                                           │         │
│ L  │   (a left panel opens here when a tool is active)         │         │
├────┴───────────────────────────────────────────────────────────┴─────────┤
│  film-strip thumbnails (optional, collapsible)                            │
└──────────────────────────────────────────────────────────────────────────┘
```

### 4.1 Top bar (minimal — max 5 controls)
- Left: ◆ logo → **‹ Home**, then **deck title** (inline-editable) + **autosave
  status** ("Saved" / "Saving…"). *(Remove the manual Save button — autosave.)*
- Right: **▶ Present**, **Share / Export ▾** (PPTX · PDF · Web link · …), and the
  **account / engine badge**.
- Everything else moves into the left tools rail (below).

### 4.2 Left tools rail (vertical icon bar, ~56px) + sliding panel
The activity bar. Clicking an icon opens **one** panel (~300px) to its right;
clicking again closes it. Only one open at a time. Five tools:

| Icon | Tool | Panel contents (existing features grouped) |
|------|------|--------------------------------------------|
| ▤ | **Slides** | Outline list + thumbnails; drag-to-reorder; **+ Add slide** (archetype picker); duplicate / delete. *(Replaces filmstrip + Outline tab + slide-ops buttons.)* |
| ✦ | **AI** | **Generate / regenerate**; **Transform** (Translate, Retarget audience, Change tone, Make concise, Expand); **Coach** (Speaker notes, Q&A & objections, Simulate audience). All "AI acts on the deck." |
| ◐ | **Design** | **Theme** gallery (8 themes as swatch cards); **Brand**: extract from URL → editable swatches → **mood chips** (Professional/Colorful/Minimal/Elegant/Neon/Bold/Playful/Funny) → Apply; saved brands. |
| ▦ | **Data** | Upload CSV; dataset list; **bind the selected chart** to columns (x / y / aggregate); shows "computed from data" + source citation. |
| ✓ | **Review** | **Quality**: overall score, per-dimension bars, findings (click → jump to slide), **Auto-fix**; **Version history**: snapshots + restore. |

> This turns ~10 scattered top-bar buttons into **5 labelled tools**. Each panel
> is a focused column, not a floating drawer.

### 4.3 Canvas (center)
- The selected slide rendered large (16:9), centered, with comfortable margins.
- A **slim floating slide toolbar** under it: ‹ prev · `03 / 14` · next › ·
  **+ slide** · **layout** (archetype swap) · duplicate ⧉ · delete 🗑.
- Optional **collapsible filmstrip** along the bottom (or fold it entirely into
  the Slides panel — designer's call; I lean toward Slides panel to keep the
  canvas tall).
- Inline editing later (click text on canvas to edit) is a future enhancement —
  for v1 editing happens in the right inspector.

### 4.4 Right inspector (contextual, ~320px)
- **Selected slide's properties** = the per-archetype form editor (the fields for
  cover/KPI/bento/chart/etc.), plus a **Speaker notes** field.
- Header: archetype name + a **switch-archetype** control.
- **Advanced ▾** (collapsed by default): raw **IR / JSON** for this slide (and a
  "whole deck JSON" toggle) with Apply. *(Demotes the developer view out of the
  default 3-tab clutter.)*
- When nothing is selected: a gentle empty state ("Select a slide to edit").

---

## 5. PRESENT screen (keep, lightly polish)
Fullscreen: current slide fills the viewport; bottom bar with **timer**,
`slide x / y`, ‹ › nav, **Notes** toggle (shows speaker notes), **Exit**.
Arrow keys navigate, `Esc` exits. (Already built — just restyle to match.)

---

## 6. Feature → new home (nothing is lost)

| Existing feature | New location |
|---|---|
| Generate (prompt/audience/detail/slides) | **Home** hero + **AI** panel (regenerate) |
| Import PPTX / URL / Text | **Home** secondary row |
| Deck library / open / delete | **Home** library grid |
| Slide nav / add / dup / delete / reorder | **Canvas** toolbar + **Slides** panel |
| Outline view | **Slides** panel |
| Slide form editor | **Right inspector** |
| IR / JSON editor | **Right inspector → Advanced** |
| Theme picker (8) | **Design** panel |
| Brand extract + swatches + moods | **Design** panel |
| Data: CSV + bind chart | **Data** panel |
| Quality check + auto-fix | **Review** panel |
| Transform (5 actions) | **AI** panel |
| Coach (notes / Q&A / audience) | **AI** panel |
| Version history | **Review** panel |
| Present | **Top bar** |
| Export PPTX/PDF/HTML | **Top bar → Share/Export** |
| Save | **autosave** (status in top bar) |

---

## 7. Layout & sizing reference (so it maps to code)
- Canvas stage: 16:9, max-width ~1180px, scales down responsively.
- Left rail: 56px icons. Tool panel: 300–320px. Right inspector: 320–340px.
- Top bar: 48–54px. Filmstrip (if kept): 84–96px, collapsible.
- Breakpoints: ≥1280px = full 3-zone; 1024–1280 = inspector collapses to a toggle;
  <1024 = panels become overlays (editor is desktop-first, mobile = view/present
  only).

---

## 8. Visual direction (designer owns this; here are the constraints)
- **Dark app chrome** (the deck content provides the color); current palette is a
  fine baseline (`--bg #0a0a0f`, accent `#7c5cff`, `#22d3ee`).
- Clear **8-pt spacing scale**, generous padding, fewer borders — use elevation/
  background steps instead of lines to separate zones.
- One **icon set** (outline, ~20px) for the rail and toolbars.
- Distinct **states** for every actionable surface: default / hover / active /
  loading / disabled / error.
- **Motion:** panels slide in (150–200ms), progress bars for long AI tasks
  (generate ~30–90s, brand extract ~25s) — never a frozen/blank wait.

---

## 9. What I need from the designer (to implement)
1. **High-fidelity mockups** of: Home (empty + populated), Editor (each of the 5
   tool panels open), Right inspector (a couple of archetypes), Present.
2. **Component states** (default/hover/active/loading/disabled/error) for: buttons,
   selects, the rail icons, deck cards, mood/theme cards, findings list, progress bar.
3. **Design tokens**: color, spacing, radius, typography scale, shadows — as a list
   or a Figma styles page (I'll map them to CSS variables).
4. **Icon set** (or names from Lucide/Phosphor so I can pull them).
5. **Redlines/spacing** on at least the Editor frame so the 3-zone layout is exact.

Hand me those and I'll build it screen-by-screen against this structure.
```
