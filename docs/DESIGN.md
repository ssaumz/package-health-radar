---
name: Package Health Radar
description: One quiet ivory and sage look, shared by the landing page and the app.
colors:
  bg: "#f7f5ef"
  surface: "#fffefb"
  sunken: "#efece3"
  line: "#e4e0d5"
  line-strong: "#cdc8b9"
  text: "#262b2b"
  text-2: "#555b58"
  muted: "#646964"
  accent: "#4c6853"
  accent-deep: "#3f5b47"
  accent-soft: "#e5ece2"
  accent-line: "#c9d6c6"
  low: "#478463"
  low-text: "#3f5b47"
  medium: "#d0922a"
  medium-text: "#7d590f"
  medium-soft: "#f6ecd3"
  risk: "#b5452e"
  risk-text: "#9c3d2a"
  risk-soft: "#f7e7e0"
  none: "#a5a699"
typography:
  display:
    fontFamily: "'Schibsted Grotesk Variable', system-ui, sans-serif"
    fontSize: "64px"
    fontWeight: 600
    lineHeight: 1.04
    letterSpacing: "-0.034em"
  headline:
    fontFamily: "'Schibsted Grotesk Variable', system-ui, sans-serif"
    fontSize: "30px"
    fontWeight: 600
    lineHeight: 1.2
    letterSpacing: "-0.02em"
  title:
    fontFamily: "'Schibsted Grotesk Variable', system-ui, sans-serif"
    fontSize: "18px"
    fontWeight: 600
    lineHeight: 1.35
    letterSpacing: "-0.005em"
  body:
    fontFamily: "'Schibsted Grotesk Variable', system-ui, sans-serif"
    fontSize: "15px"
    fontWeight: 400
    lineHeight: 1.55
  label:
    fontFamily: "'Schibsted Grotesk Variable', system-ui, sans-serif"
    fontSize: "14px"
    fontWeight: 500
  caption:
    fontFamily: "'Schibsted Grotesk Variable', system-ui, sans-serif"
    fontSize: "13px"
    fontWeight: 400
  mono:
    fontFamily: "'Geist Mono Variable', ui-monospace, monospace"
    fontSize: "14px"
    fontWeight: 500
    lineHeight: 1.4
    letterSpacing: "-0.01em"
rounded:
  sm: "4px"
  md: "6px"
  lg: "10px"
spacing:
  s1: "4px"
  s2: "8px"
  s3: "12px"
  s4: "16px"
  s5: "24px"
  s6: "32px"
  s7: "48px"
components:
  button:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.text}"
    typography: "{typography.label}"
    rounded: "{rounded.md}"
    padding: "0 16px"
    height: "38px"
  button-hover:
    backgroundColor: "{colors.sunken}"
  button-primary:
    backgroundColor: "{colors.accent}"
    textColor: "#ffffff"
    typography: "{typography.label}"
    rounded: "{rounded.md}"
    padding: "0 16px"
    height: "38px"
  button-primary-hover:
    backgroundColor: "{colors.accent-deep}"
  field:
    backgroundColor: "{colors.surface}"
    rounded: "{rounded.md}"
    padding: "0 12px"
    height: "38px"
  nav-item:
    textColor: "{colors.text-2}"
    rounded: "{rounded.md}"
    padding: "0 12px"
    height: "36px"
  nav-item-current:
    backgroundColor: "{colors.accent-soft}"
    textColor: "{colors.accent-deep}"
  panel:
    backgroundColor: "{colors.surface}"
    rounded: "{rounded.lg}"
  tag:
    textColor: "{colors.text-2}"
    rounded: "{rounded.sm}"
    padding: "1px 7px"
---

# Design System: Package Health Radar

## Overview

**Creative North Star: "The Workspace"**

Ivory paper, sage green, small type and thin lines, built for reading evidence closely. The landing page and the app share one look, so opening the demo never feels like arriving somewhere else.

The owner chose this on purpose. A bolder landing page ("The Scorecard", kept in `.impeccable/archive/scorecard/`) was built and set aside because it did not match the app and read as a product launch.

**Key Characteristics:**
- Light, flat in color, and calm. No gradients, glass or glow as decoration.
- Small radii and hairline borders.
- Risk is shown by shape and words as well as color.
- The landing page shows real product parts filled with sample data, not illustrations.

## Colors

All tokens live in `frontend/src/styles.css`. The landing page adds none of its own.

### Primary
- **Sage** (`accent`): the one accent. Primary buttons, focus, selected states and chart lines.
- **Deep Sage** (`accent-deep`): links, the current navigation item and primary-button hover.
- **Soft Sage** (`accent-soft`) with **Sage Line** (`accent-line`): search and import areas, the current navigation item, and the worked example on the landing page.

### Score colors
Bands are the same everywhere: Few signals (0 to 29), Some signals (30 to 59), Needs review (60 to 100).

| Band | Mark | Text | Soft fill |
| --- | --- | --- | --- |
| Few signals | `low` | `low-text` | `accent-soft` |
| Some signals | `medium` | `medium-text` | `medium-soft` |
| Needs review | `risk` | `risk-text` | `risk-soft` |
| Not checked | `none`, dotted | words only | none |

### Neutral
- **Ivory** (`bg`), **Paper** (`surface`) and **Sunken Ivory** (`sunken`): page, panels and controls, and recessed areas or hover.
- **Hairline** (`line`) and **Strong Hairline** (`line-strong`): dividers and panel edges; control edges.
- **Charcoal** (`text`), **Soft Charcoal** (`text-2`) and **Muted** (`muted`): main, supporting and tertiary text.

## Typography

**Font:** Schibsted Grotesk (with system-ui)
**Mono Font:** Geist Mono (with ui-monospace), for package names and code

### Hierarchy
- **Display** (600, 64px, 1.04): the landing page headline only. 52px at 1000px and below, 36 to 48px on phones.
- **Landing headings** (600, 34px, 1.18): section headings on the landing page; 28px at 760px and below.
- **Headline** (600, 30px, 1.2): page titles in the app; 25px on phones.
- **Title** (600, 18px, 1.35): panel, card and section headings.
- **Body** (400, 15px, 1.55): text, usually 52 to 75ch wide. Landing lead text is 17 to 20px.
- **Label and caption** (14px and 13px): controls and tables; table headers, ranges and notes.
- **Mono** (14px): package names in lists, tables and code. The report heading uses it at 22px.

### Named Rules
**The Steady Figures Rule.** Numbers that are compared or change in place use tabular figures.

## Layout

**Landing page.** Content is up to 1120px wide. The first screen is centered: headline, one sentence, two actions, then a large picture of the dashboard, up to 1240px wide. Below it: a worked scoring example on soft sage, five capability cards (two wide, then three), four steps with the scoring rules, how it is built, and a closing call to action. At 1000px the example and scoring panels stack. At 760px the picture is shortened to end after the risk chart. At 560px everything is one column.

**App.** A fixed 228px sidebar with a content column up to 1228px wide. Panels use 24px padding. At 1120px side-by-side summaries stack. At 900px the sidebar becomes a sticky tab row and controls grow to at least 44px, with 16px input text. At 600px page padding and headings shrink. The watchlist responds to its own width: at 780px its rows become short entries instead of a sideways-scrolling table.

## Elevation & Depth

Flat at rest. Depth comes from ivory, paper and sunken tones plus hairlines. Shadows are soft and warm.

### Shadow Vocabulary
- **Lift** (`box-shadow: 0 1px 2px rgba(60, 54, 38, 0.05), 0 12px 32px rgba(60, 54, 38, 0.08)`): the sticky progress bar, the landing page's dashboard picture, and a capability card on hover.
- **Float** (`box-shadow: 0 2px 6px rgba(60, 54, 38, 0.08), 0 24px 64px rgba(60, 54, 38, 0.2)`): menus, the package report, dialogs, toasts and tour cards.

### Named Rules
**The Earned Shadow Rule.** In the app, a shadow means the element floats over the page. Panels and cards in the page never have one at rest.

## Shapes

Corners are gently rounded: 4px for tags and menu items, 6px for controls, 10px for panels, cards and dialogs. Borders are 1px. Dashed borders mean a drop area, an empty state or unassigned items. Circles are for risk marks, step numbers and the dots that stand for packages.

## Components

### Buttons
Compact (38px high, 6px corners); 46px on the landing page. Default is paper with a strong hairline; primary is sage with white text and darkens on hover. Risky actions turn soft red only on hover. Package search uses a taller 54px pair. Focus is a 2px sage outline.

### Chips and status
- **Risk mark:** a 10px circle. Outline is Few signals, half filled is Some signals, filled is Needs review, dotted is Not checked. The score and its words follow the mark.
- **Tag:** a small outlined label (4px corners, 12px type).
- **Package chip:** a package name in mono on paper with a hairline. Selected is soft sage in the search and solid sage in the landing page example.
- **Mode label:** "Demo · Sample data" on soft ochre, or "Live data" on soft sage. It stays at the top of every app page.

### Cards / Containers
- **Panel:** paper, hairline border, 10px corners, 20 to 24px padding, no shadow.
- **Feature area:** soft sage with a sage line, used for package search and import.
- **Capability card (landing):** a panel with a heading, one sentence, a small piece of real product interface and one link that covers the whole card.

### Inputs / Fields
Paper, strong hairline, 6px corners, 38px high. On focus the border turns sage. Errors use a soft red area with dark red text that says what went wrong.

### Navigation
- **Landing page:** the logo and two text links (Features, How it works). GitHub is not in the top navigation; it appears in the build section and the footer.
- **App:** sidebar items (36px high) with a soft sage fill when current; on small screens, tabs with a 2px sage underline.

### Worked example (landing)
Pick one of four sample packages to see its five signals, the points each added, the sum and the score on its scale. It uses the same words, scale and sum as a real report. Each signal links to its sample source.

### Dashboard picture (landing)
The real overview drawn at 84% size: not focusable, not clickable and hidden from screen readers, with a caption that says it is a picture. Change its look by changing the app.

### Motion
Controls change over 160ms. The package report slides in over 200ms. Reduced motion cuts animations to almost nothing.

## Do's and Don'ts

### Do:
- **Do** use the shared tokens on the landing page, so it matches the app.
- **Do** give every score its band words: Few signals, Some signals, Needs review or Not checked.
- **Do** label sample data as fictional wherever it appears.
- **Do** aim for WCAG AA contrast and full keyboard use. This is an aim, not a set requirement (see PRODUCT.md).

### Don't:
- **Don't** give the landing page its own colors or typeface.
- **Don't** use gradients, glass or glow as a visual style. Two functional exceptions exist: the hard half fill of the Some signals mark, and the fade mask that hints at more filters on narrow screens.
- **Don't** put author names, credits or license text on the website.
- **Don't** add GitHub to the landing page's top navigation.
- **Don't** make a dark theme. The site must look distinct from the owner's other, dark project.
