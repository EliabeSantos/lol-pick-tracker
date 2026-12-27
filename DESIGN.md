---
name: LoL Pick Tracker
description: A dark match-analysis workspace for reviewing League of Legends pick-order swaps.
colors:
  night: "#061316"
  deep-ink: "#091a1f"
  petrol: "#102b32"
  panel: "#0c2026"
  raised: "#173941"
  border: "#29434a"
  paper: "#eef5f1"
  mist: "#9ab0ad"
  coral: "#ff7058"
  coral-deep: "#df5745"
  mint: "#bde3d0"
  amber: "#edc479"
typography:
  display:
    fontFamily: "Space Grotesk, Segoe UI, sans-serif"
    fontSize: "48px"
    fontWeight: 600
    lineHeight: 1.04
    letterSpacing: "-0.055em"
  title:
    fontFamily: "Space Grotesk, Segoe UI, sans-serif"
    fontSize: "17px"
    fontWeight: 600
    lineHeight: 1.25
    letterSpacing: "-0.03em"
  body:
    fontFamily: "DM Sans, Segoe UI, sans-serif"
    fontSize: "14px"
    fontWeight: 400
    lineHeight: 1.5
  label:
    fontFamily: "DM Sans, Segoe UI, sans-serif"
    fontSize: "10px"
    fontWeight: 600
    lineHeight: 1.4
  data:
    fontFamily: "ui-monospace, SF Mono, Consolas, monospace"
    fontSize: "10px"
    fontWeight: 500
    lineHeight: 1.5
rounded:
  square: "3px"
  small: "7px"
  panel: "10px"
spacing:
  compact: "8px"
  section: "16px"
  page: "24px"
components:
  primary-action:
    backgroundColor: "{colors.coral}"
    textColor: "{colors.night}"
    rounded: "{rounded.square}"
    height: "38px"
  analysis-surface:
    backgroundColor: "{colors.panel}"
    textColor: "{colors.paper}"
    rounded: "{rounded.panel}"
    padding: "21px 23px"
---

# Design System: LoL Pick Tracker

## Overview
**Creative North Star: The Night Match Lab**

The desktop app borrows the site's deep petrol identity, coral action color, mint evidence color, geometric display type, and restrained rule work. The desktop version turns those ingredients into a night match lab: a full-width navigation masthead and broad comparison surfaces sit against a nearly black teal canvas. It is designed for competitive players who scan the result first and open the timeline and match record only when the evidence needs inspection.

The visual change is structural as well as chromatic. The app uses a top navigation bar, flat data regions, narrow coral markers, large typographic outcome values, and thin petrol rules. The match review gives the ally and enemy independent color tracks. Coral identifies an action or accepted-swap group; mint identifies allied performance and the evidence that supports it. The interface stays local, observational, bilingual, and legible without a network connection.

**Key Characteristics:**
- Near-black petrol canvas with deep teal surfaces, not neutral graphite cards.
- Coral and mint are large, purposeful parts of the app's identity.
- Site typography is bundled locally in the desktop app.
- Flat comparison boards and table rules replace repeated rounded KPI tiles.
- Sample counts stay close to result rates; missing results stay missing.

## Colors
The palette takes the site's ink, coral, and mint, then moves the light surfaces into deep petrol for the desktop workspace.

### Primary
- **Night Ink** (#061316): Main desktop canvas and deepest text-on-coral surface.
- **Deep Ink** (#091a1f): Persistent top navigation and full-width chrome.
- **Petrol** (#102b32): Dominant identity surface for the main impact board.
- **Coral** (#ff7058): Primary actions, active navigation, and accepted-swap emphasis.
- **Mint** (#bde3d0): Ally comparison series and positive lane deltas.

### Neutral
- **Panel Ink** (#0c2026): Panels and secondary work regions.
- **Raised Petrol** (#173941): Chart surfaces and selected content.
- **Petrol Rule** (#29434a): Table and section dividers.
- **Paper** (#eef5f1): Primary text.
- **Mist** (#9ab0ad): Supporting labels and metadata.
- **Amber** (#edc479): Pending or incomplete collector states.

### Named Rules
**The Site DNA Rule.** Keep the site's dark ink, coral mark, mint evidence, and geometric typography visible in the app shell and every screen.

**The Compare In Color Rule.** Ally evidence is mint; enemy evidence is coral. Keep these colors distinct in charts, matchup summaries, and lane deltas.

## Typography
**Display / Body / Label-Mono Fonts:** Locally bundled Space Grotesk for the wordmark, headings, and measured outcome values; locally bundled DM Sans for body copy and controls; system monospace only for file paths and technical detail.

### Hierarchy
- **Display** (600, 31–48px, 1.04 line height, -0.055em tracking): Page titles and the primary comparison.
- **Title** (600, 15–19px, 1.25 line height, -0.03em tracking): Section titles and data headings.
- **Body** (400–600, 11–14px, 1.5 line height): Explanations, filters, and forms.
- **Label** (600–700, 9–11px): Table headings, field labels, and status names.
- **Data** (500–600, 10–12px): Technical paths and exact data where monospaced digits improve scanning.

## Layout
The application uses a sticky full-width top bar with the product mark, four navigation items, and a local-data indicator. Main content uses a 1540px maximum width and 24px section spacing. The overview opens with one broad swap-outcome board; secondary totals and recent matches follow. History and lane-impact tables retain their columns inside explicit horizontal scroll regions. Settings stack status, configuration, and storage regions when the viewport is below 1050px. At 700px, navigation becomes a horizontally scrollable second row and review details stack for narrow screens.

## Elevation & Depth
Use color fields and thin rules to separate regions; avoid soft card shadows. The review dialog uses one deep shadow over a near-black backdrop. The top bar is a solid surface, not decorative glass.

**Shadow Vocabulary:** `0 24px 80px rgba(0, 0, 0, 0.65)` for the match review dialog only.

## Shapes
Use square 3px corners for primary controls and badges, 7px for compact input groups, and 10px for larger panels. Keep rules thin and petrol-toned. A strong coral edge appears only when it marks active navigation or the main analysis board.

## Components
**Top navigation** uses a deep ink band, local product mark, standard page buttons, and a coral underline for the selected page. The local-data status sits at the far end of the bar.

**Impact board** spans the content area with petrol fill, one coral top marker, and two unboxed comparison columns separated by a rule. Each result rate stays beside its known-result count.

**Data tables** use thin horizontal rules and a raised petrol header. The real table remains intact, and the scroll region makes extra columns available without squeezing values.

**Review dialog** uses a sticky deep ink masthead. Ally and enemy matchup summaries and timeline lines use mint and coral, respectively. Checkpoint cards remain flat and keep missing values visibly missing.

**Primary actions** are coral with near-black text. Secondary actions are transparent with a petrol border. Both have visible focus states and usable disabled states.

**Settings** show client readiness first, then editable preferences, then local data paths. Unsaved changes, save success, and save errors appear in context.

## Do's and Don'ts

### Do:
- **Do** keep the top navigation and deep petrol world consistent across all screens.
- **Do** use coral for active actions and mint for allied evidence.
- **Do** bundle Space Grotesk and DM Sans so the app renders its identity offline.
- **Do** keep each sample count beside the rate it qualifies.
- **Do** preserve local data, English and Brazilian Portuguese, and all current League client workflows.

### Don't:
- **Don't** return to graphite-and-gold cards as the main screen language.
- **Don't** use the same semantic color for ally and enemy performance.
- **Don't** present observational associations as proof that a swap caused a match result.
- **Don't** hide missing match values behind zeroes.
- **Don't** load interface fonts from the network at runtime.
