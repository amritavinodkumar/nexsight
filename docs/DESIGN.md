# Design system

## Design direction

The visual language follows a **dashboard design supplied by the product owner** (two screenshots of a
dark and a light dashboard). NexSight takes that design's structure and feel: a top pill navigation instead of
a sidebar, a large "Welcome back" heading, a row of metric cards, frosted rounded cards over artwork, and
solid colour pills. It is applied to NexSight's own content, components and artwork. No images, text or
assets from the reference are reused. The background artwork is original SVG drawn in
`components/Backdrop.tsx`.

## Intent

NexSight is used by senior people under time pressure, and it handles sensitive material. The interface therefore
aims to feel **calm, exact and trustworthy**:

- **Briefing first.** Every dashboard opens with "Welcome back, *name*!", the identity lens and scope, metric
  cards, and a *Today's briefing* card. The briefing is a natural-language summary generated from the same
  scoped records as the numbers beside it.
- **Evidence is one click away.** Every figure, chart cell and signal drills down to the records behind it, and
  the drill-down respects the viewer's permissions.
- **Uncertainty is visible.** Confidence rings, *Detected pattern* versus *Verified* pills, "low base" in place
  of misleading percentages, and explicit notes about what a pattern is and is not.
- **Provenance is always on screen.** The top bar carries a *Data · Demonstration* (or *Live · Teams*) pill,
  which becomes a compact *Demo* pill on phones. Demonstration data can never be mistaken for synchronised data.
- **Sensitive by default.** Conduct content is blurred until a reviewer chooses to reveal it. Restricted areas
  carry a lock and a rose-toned notice.

## Tokens

Colours are RGB triplets in CSS variables (`src/index.css`), consumed by Tailwind as
`rgb(var(--token) / <alpha>)`. The same class names therefore work in both themes.

| Token | Dark | Light | Role |
|---|---|---|---|
| `canvas` | near-black | pastel lilac (behind the art) | page background |
| `surface` | charcoal at 78% with blur | white at 90% with blur | frosted cards (`.panel`) |
| `raised` / `sunken` | lighter / darker charcoal | soft greys | nested tiles (`.tile`), inputs, tab tracks |
| `ink` / `muted` / `faint` | white → grey | near-black → grey | text hierarchy |
| `lav` | periwinkle | deeper periwinkle | primary accent, NexSight AI, follow-up |
| `rose` | pink | magenta | high impact, restricted, waiting |
| `amber` | orange | burnt orange | attention, pending |
| `mint` | green | forest green | resolved, rising badge |
| `azure`, `cyan` | sky, teal | darker sky, teal | information, verified |
| `on-accent` | near-black | white | text on solid accent pills, chosen for contrast |

Light-mode accents are darkened so white pill text keeps contrast. Dark-mode accents are bright, and pills there
use dark text.

**Category colours** are fixed per concern category (`CATEGORY_COLORS`) and reused across bars, heat-matrix
cells, segmented bars and donuts.

## Type

- **Plus Jakarta Sans** (display): large, medium-weight, tightly tracked headings (`Welcome back…` at 46px) and
  big metric numbers.
- **Inter** (body) for text and tables, with tabular numerals (`.tabular`) in every count.
- **JetBrains Mono** for identifiers (issue refs `NX-1004`, citation chips `[S108]`, audit actions).

All fonts are bundled through `@fontsource-variable`, with no third-party font CDN. This keeps the CSP strict.

## Layout and components

- **Top bar** (`components/Layout.tsx`):
  - Left: a round ⋮ menu button that opens a sheet with every section, grouped (Intelligence, Action, Workspace,
    System), plus the identity lens card; a date pill with the period selector on analytic pages; and the
    data-provenance pill.
  - Centre: a *Search or ask… ⌘K* pill.
  - Right: nav pills (Dashboard plus up to three of the identity's highest-priority sections, with the rest
    under *More*), a bell, a NexSight AI button (⌘J), and an avatar menu (identity, lens, scope, theme, settings,
    sign out).
  - The active pill is inverted: white on dark, black on light.
- **Cards:** `.panel` (22px radius, frosted), `.tile` for nested cards, and `.glass` for top-bar pills.
- **Components** (`components/ui.tsx`):
  - StatCard: label, optional green "+N rising" pill, an icon in a solid circle, and a big number with a unit.
  - Figure: a tile version of StatCard.
  - SegmentBar: multi-colour segments with a dot legend.
  - Confidence and Ring: progress rings.
  - Solid-pill Badges (Status, Priority and Impact).
  - Segmented: pill tabs with an inverted active tab.
  - Also Panel, PageHeader, Drawer (a floating rounded sheet), Modal, Note, Restricted, Empty, and Skeleton.
- **Buttons:** `.btn-primary` is a contrast pill (ink on canvas). `.btn-accent`, `.btn-ghost` and `.btn-outline`
  are pills too.
- **Charts** (`components/charts.tsx`, Recharts): CategoryBars, ActivityArea, IssueFlow, ResponseTrend, Donut,
  and HeatMatrix. They read the same tokens, so they follow the palette and theme.

## Motion and states

- Short rise and fade on page entry, pulse dots for live states, smooth drawers, and a spinning icon only while
  a sync is actually running.
- Skeletons match the final layout. Empty states explain *why* something is empty. Errors show the server's
  message (for example, the exact missing Graph permission).

## Accessibility

- Visible focus rings, a full keyboard path (⌘K palette, ⌘J assistant, Esc closes overlays), labelled icon
  buttons, and `aria` labels on inputs and selects.
- Colour is never the only signal: statuses carry text, trends carry arrows and values, and severity carries a
  label.
- Responsive from phone to wide desktop. Below `xl` the nav pills move into the ⋮ menu sheet. Below `md` the
  metric cards form a two-column grid and the provenance pill becomes a compact *Demo* pill, which is never hidden.
