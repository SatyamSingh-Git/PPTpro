---
name: DeckForge Executive
colors:
  surface: '#051424'
  surface-dim: '#051424'
  surface-bright: '#2c3a4c'
  surface-container-lowest: '#010f1f'
  surface-container-low: '#0d1c2d'
  surface-container: '#122131'
  surface-container-high: '#1c2b3c'
  surface-container-highest: '#273647'
  on-surface: '#d4e4fa'
  on-surface-variant: '#c9c4d8'
  inverse-surface: '#d4e4fa'
  inverse-on-surface: '#233143'
  outline: '#938ea1'
  outline-variant: '#484555'
  surface-tint: '#cabeff'
  primary: '#cabeff'
  on-primary: '#31009a'
  primary-container: '#947dff'
  on-primary-container: '#2a0088'
  inverse-primary: '#603ce2'
  secondary: '#5de6ff'
  on-secondary: '#00363e'
  secondary-container: '#00cbe6'
  on-secondary-container: '#00515d'
  tertiary: '#c8c5cd'
  on-tertiary: '#303036'
  tertiary-container: '#929097'
  on-tertiary-container: '#2a292f'
  error: '#ffb4ab'
  on-error: '#690005'
  error-container: '#93000a'
  on-error-container: '#ffdad6'
  primary-fixed: '#e6deff'
  primary-fixed-dim: '#cabeff'
  on-primary-fixed: '#1c0062'
  on-primary-fixed-variant: '#4816cb'
  secondary-fixed: '#a2eeff'
  secondary-fixed-dim: '#2fd9f4'
  on-secondary-fixed: '#001f25'
  on-secondary-fixed-variant: '#004e5a'
  tertiary-fixed: '#e4e1e9'
  tertiary-fixed-dim: '#c8c5cd'
  on-tertiary-fixed: '#1b1b20'
  on-tertiary-fixed-variant: '#47464c'
  background: '#051424'
  on-background: '#d4e4fa'
  surface-variant: '#273647'
typography:
  display-lg:
    fontFamily: Inter
    fontSize: 48px
    fontWeight: '700'
    lineHeight: 56px
    letterSpacing: -0.02em
  display-lg-mobile:
    fontFamily: Inter
    fontSize: 32px
    fontWeight: '700'
    lineHeight: 40px
  headline-md:
    fontFamily: Inter
    fontSize: 24px
    fontWeight: '600'
    lineHeight: 32px
  title-lg:
    fontFamily: Inter
    fontSize: 18px
    fontWeight: '600'
    lineHeight: 24px
  body-md:
    fontFamily: Inter
    fontSize: 14px
    fontWeight: '400'
    lineHeight: 20px
  label-sm:
    fontFamily: Inter
    fontSize: 12px
    fontWeight: '500'
    lineHeight: 16px
    letterSpacing: 0.05em
rounded:
  sm: 0.25rem
  DEFAULT: 0.5rem
  md: 0.75rem
  lg: 1rem
  xl: 1.5rem
  full: 9999px
spacing:
  unit: 8px
  rail-width: 72px
  panel-width: 320px
  gutter: 24px
  margin-mobile: 16px
  margin-desktop: 32px
---

## Brand & Style
The design system for this product is engineered for high-velocity creation and professional output. It targets power users who require a high-density, "command center" aesthetic that remains elegant and focused.

The style is **Modern Corporate** with a "pro-dark" twist. It leverages a dark app chrome to reduce eye strain during long creation sessions and uses vibrant, high-energy accents to highlight AI-driven insights and primary actions. The emotional response should be one of competence, precision, and futuristic capability. Visual hierarchy is achieved through tonal layering and "glow" states rather than traditional borders, creating a seamless, integrated interface.

## Colors
This design system utilizes a "Deep Space" palette. The foundation is `#0a0a0f`, providing a true-black base for maximum contrast with content.

- **Primary (Electric Purple):** Reserved for primary calls-to-action, AI-generation triggers, and active selection states.
- **Secondary (Cyan):** Used for data visualization, progress indicators, and secondary highlights.
- **Surface Tiers:** UI depth is managed through three specific steps:
    - **Surface:** The global background.
    - **Surface-Container:** Sidebar rails, bottom bars, and property panels.
    - **Surface-Container-High:** Floating cards, hover states, and modal dialogs.
- **Status:** Semantics use high-chroma emerald, rose, and amber to ensure visibility against the dark background.

## Typography
The system uses **Inter** exclusively to maintain a systematic, utilitarian feel. The hierarchy is strictly enforced to manage information density.

- **Headlines:** Use Semi-Bold (600) or Bold (700) with slight negative letter-spacing for a "locked-in" professional look.
- **Body:** Set at 14px for the primary workspace to allow for high-density property panels.
- **Labels:** Uppercase is permitted for small labels (12px) to differentiate metadata from content.
- **Mobile scaling:** Display styles drop significantly in size but maintain weight to preserve the "Power-user" impact on smaller screens.

## Layout & Spacing
The system follows a strict **8-pt grid**. All margins, paddings, and component heights must be multiples of 8.

- **Layout Model:** A hybrid fixed-fluid model. 
    - A fixed **Navigation Rail** (72px) sits on the far left.
    - Contextual **Property Panels** (320px) anchor to the right.
    - The central **Stage** is fluid, resizing the 16:9 deck canvas based on available viewport.
- **Grid:** Use a 12-column grid for dashboard views with 24px gutters.
- **Density:** High. Padding inside panels should favor 8px or 16px to maximize tool visibility.

## Elevation & Depth
Depth is created through **Tonal Layering** and **Subtle Inner Glows**. 

Avoid traditional drop shadows which can feel muddy on dark backgrounds. Instead:
- **Level 0 (Base):** `#0a0a0f`.
- **Level 1 (Panels):** `#16161e`.
- **Level 2 (Cards):** `#1f1f29` with a 1px top-edge highlight (opacity 10% white) to simulate light catching the edge.
- **Active States:** Instead of a shadow, use a subtle outer glow using the Primary color (`#7c5cff`) with a 20px blur at 15% opacity to signify focus.

## Shapes
The shape language is controlled and sophisticated. 
- **Standard Components:** 8px radius (Buttons, Input Fields, Small Chips).
- **Large Containers:** 12px-16px radius (Deck Thumbnails, Contextual Panels, Modals).
- **Interactive Elements:** Maintain a "Soft" feel that avoids being fully circular (except for icon buttons) to keep the professional, high-tooling aesthetic.

## Components
- **Buttons:** 
    - *Primary:* Solid Electric Purple with white text. 
    - *Ghost:* No border, Cyan text, appears as `Surface-Container-High` on hover.
- **Navigation Rail:** Vertical strip featuring 24px outline-style icons. Active state is indicated by a 3px vertical purple bar on the left edge.
- **Deck Cards:** 16:9 aspect ratio containers. Use `Surface-Container-High` as the base. Title and metadata reside in a semi-transparent blur bar at the bottom of the card.
- **Theme Chips:** Large visual cards (approx 120px width) that preview color palettes. Use a 12px corner radius.
- **Progress Bars:** Thin 4px tracks. The "staged labels" appear above the track in `label-sm` typography, changing color to Cyan as the stage is completed.
- **Input Fields:** Filled style (`Surface-Container-High`) with no border. On focus, a 2px bottom stroke of Cyan is revealed.
- **Contextual Panels:** Fixed 320px width. Use `Surface-Container` as the background with internal sections separated by 8px vertical gaps rather than lines.