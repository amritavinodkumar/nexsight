# Design system

## About reference research

The brief asked for research of Dribbble references. **That research could not be performed:** `dribbble.com`
is not reachable from the environment this was built in (DNS resolution failed and the host is outside the
network allowlist). Rather than claim inspiration from references never seen, NEXORA uses a deliberate,
self-contained design system built from the product's own needs, described below.

## Intent

NEXORA is used by senior people under time pressure, and it handles sensitive material. The interface therefore
aims to feel **calm, exact and trustworthy**:

- **Briefing first.** Every dashboard opens with a written briefing: a natural-language summary generated from
  the same records as the numbers beside it, with a greeting. Charts support the briefing; they don't replace it.
- **Evidence is one click away.** Every figure, chart cell and signal drills down to the records behind it, and
  the drill-down respects the viewer's permissions.
- **Uncertainty is visible.** Confidence meters, *Detected pattern* versus *Verified* badges, "low base" in place
  of misleading percentages, and explicit notes about what a pattern is and is not.
- **Sensitive by default.** Conduct content is blurred until a reviewer chooses to reveal it. Restricted areas
  carry a lock eyebrow and a rose-toned notice.

## Tokens

Colours are RGB triplets in CSS variables (`src/index.css`), consumed by Tailwind as
`rgb(var(--token) / <alpha>)`. The same class names therefore work in both themes.

| Token | Dark | Role |
|---|---|---|
| `canvas` | deep navy `#0A0F1F` | page background |
| `surface` / `raised` | navy-charcoal steps | panels, hover and inset areas |
| `line` / `line-strong` | low-contrast blue-grey | hairlines, focus-adjacent borders |
| `ink` / `muted` / `faint` | near-white → slate | text hierarchy (contrast checked for body text) |
| `lav` (lavender) | primary accent | actions, focus, selection, NEXORA AI |
| `azure` (muted blue), `cyan` | secondary accents | information, confidence meters |
| `mint` / `amber` / `rose` | status | resolved/healthy · waiting/attention · high-impact/restricted |

Light mode inverts the surfaces to cool paper tones and darkens the accents to keep contrast.

**Category colours** are fixed per concern category (`CATEGORY_COLORS`) and reused across bars, heat-matrix
headers, donuts and badges, so "Infrastructure" is always the same amber in every view.

## Type

- **Manrope** (display) for headings and large figures: geometric, slightly condensed and confident.
- **Inter** (body) for text and tables, with tabular numerals (`.tabular`) in every count.
- **JetBrains Mono** for identifiers (issue refs `NX-1004`, citation chips `[S108]`, capabilities, audit actions).
- Eyebrow labels (`.eyebrow`) are small, tracked uppercase that orient without shouting.

All fonts are bundled through `@fontsource-variable`, with no third-party font CDN. This keeps the CSP strict and
avoids leaking usage to external hosts.

## Layout and components

- An **asymmetric grid**: the primary narrative column is wider, with supporting evidence alongside
  (`1.4fr / 1fr`). Lists use two-pane master/detail where scanning matters (Conversations).
- **Identity lens:** a sidebar card shows who you are and the scope NEXORA has applied (Institution lens,
  Division lens, Faculty workspace, and so on). Navigation is grouped (Intelligence, Action, Workspace, System)
  and shows only what the identity can use.
- **Components** (`components/ui.tsx`): Panel, PageHeader, Badge/Status/Priority/Impact badges, Trend,
  Confidence, Sparkline, Meter, Figure, Avatar, Skeleton/PageSkeleton, Empty, ErrorState, Restricted, Segmented,
  Drawer, Modal, Field, KV, Note.
- **Charts** (`components/charts.tsx`, Recharts): CategoryBars, ActivityArea, IssueFlow, ResponseTrend, Donut,
  and a HeatMatrix (department × category) with drill-down. Charts use the theme tokens, thin gridlines and
  tooltips in the panel style.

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
- Responsive from phone to wide desktop. Below `md` the sidebar becomes a horizontal nav strip, and the top bar
  compresses (icon search, compact *Demo* badge that is never hidden).
