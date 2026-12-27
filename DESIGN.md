---
name: LoL Pick Tracker
description: A focused route analysis board for League of Legends pick-order swaps.
colors:
  bg: "#11181e"
  bg-elevated: "#172129"
  surface: "#1c2831"
  surface-raised: "#26343e"
  border: "#33424d"
  border-strong: "#4a5b66"
  text: "#f0f2ee"
  text-secondary: "#b6c0be"
  text-muted: "#95a19f"
  accent: "#d7bb75"
  positive: "#70cfad"
  negative: "#ec9184"
  warning: "#e5c47a"
typography:
  display:
    fontFamily: "Segoe UI Variable, Segoe UI, system-ui, sans-serif"
    fontSize: "34px"
    fontWeight: 650
    lineHeight: 1.12
    letterSpacing: "-0.04em"
  title:
    fontFamily: "Segoe UI Variable, Segoe UI, system-ui, sans-serif"
    fontSize: "17px"
    fontWeight: 630
    lineHeight: 1.3
  body:
    fontFamily: "Segoe UI Variable, Segoe UI, system-ui, sans-serif"
    fontSize: "14px"
    fontWeight: 400
    lineHeight: 1.5
  data:
    fontFamily: "ui-monospace, SF Mono, Menlo, Consolas, monospace"
    fontSize: "11px"
    fontWeight: 500
    lineHeight: 1.5
rounded:
  sm: "8px"
  md: "12px"
spacing:
  compact: "8px"
  section: "18px"
  page: "20px"
components:
  button-primary:
    backgroundColor: "{colors.accent}"
    textColor: "{colors.bg}"
    rounded: "{rounded.sm}"
    height: "38px"
  analysis-panel:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.text}"
    rounded: "{rounded.md}"
    padding: "20px"
---

# Design System: LoL Pick Tracker

## Overview
**Creative North Star: Route Analysis Board**

The interface should feel like a compact match lab built around one question: what changed for the ally who received the later pick, and what did the opposing laner do in response? Put the observed result first, then make the evidence easy to inspect without implying that a swap caused a win or loss.

Charcoal and mineral slate carry the workspace. Brass marks pick phases and key emphasis; mint and coral distinguish ally and enemy performance. Tables, checkpoint cards, and the match review share a clear comparison grammar so the player can move from aggregate patterns to one match without relearning the interface.

**Key Characteristics:**
- Evidence and sample counts stay close to every conclusion.
- Ally and enemy series use distinct semantic colors.
- Secondary totals remain available without competing with the main comparison.
- English and Brazilian Portuguese use the same layouts and hierarchy.

## Colors
The palette uses mineral dark surfaces and bone text, with restrained brass for pick-order emphasis and separate semantic colors for lane comparison.

### Primary
- **Brass** (#d7bb75): Pick phases, primary actions, and the main comparison emphasis.
- **Ally Mint** (#70cfad): The swapped-to ally series and positive values.
- **Enemy Coral** (#ec9184): The lane opponent series and negative values.

### Neutral
- **Graphite** (#11181e): Application background.
- **Raised Graphite** (#172129): Main content and dialog background.
- **Mineral Slate** (#1c2831): Panels and primary cards.
- **Slate Lift** (#26343e): Raised surfaces and chart cards.
- **Bone** (#f0f2ee): Primary text.
- **Mist** (#b6c0be): Secondary text.
- **Muted Mist** (#95a19f): Supporting labels and placeholders.

### Named Rules
**The Evidence First Rule.** Keep the sample count and the comparison basis visible next to any result summary.

## Typography
**Display / Body / Label-Mono Fonts:** Segoe UI Variable, Segoe UI, system-ui, sans-serif for interface text; ui-monospace, SF Mono, Menlo, Consolas, monospace for technical values.

### Hierarchy
- **Display** (650, 26–34px, 1.12 line height, -0.04em tracking): Page headings.
- **Title** (630, 15–18px, 1.3 line height): Panels and key metric groups.
- **Body** (400, 14px, 1.5 line height): Explanatory copy and controls.
- **Label** (560–650, 10–12px): Table headings, statuses, and metadata.
- **Data** (500–700, 11–12px): Paths, checkpoint deltas, and compact technical values.

## Layout
The desktop shell keeps a compact persistent sidebar beside a vertically scrolling content area. Content uses a centered maximum width of 1380px and a 20px section rhythm, with 48px horizontal padding on wide screens and 14px on narrow screens. Data tables scroll horizontally when their columns cannot fit without losing information. At 980px the settings columns stack; at 680px comparison cards and settings fields stack for narrow layouts.

## Elevation & Depth
Panels use tonal layering first, with a quiet ambient shadow on the main surface. The impact board can use a restrained radial brass tint to call attention to the central comparison. Dialogs sit above a blurred dark backdrop; their masthead remains visible while the review scrolls.

**Shadow Vocabulary:** `0 8px 28px rgba(0, 0, 0, 0.13)` for panels and `0 16px 44px rgba(0, 0, 0, 0.28)` for dialogs.

## Shapes
Use 8px for controls, compact cards, and tags; use 12px for primary panels. Borders are thin mineral slate lines. Semantic colors belong to data and status, not decorative gradients.

## Components
**Primary actions** use a brass fill, dark text, 38px minimum height, and a clear keyboard focus ring. Disabled actions remain subdued and must retain readable labels.

**Analysis panels** use slate surfaces, 20px padding, and a concise heading with explanatory text directly below. The impact board gets a brass edge and shows accepted-swap and comparison groups with sample sizes.

**Tables** use a raised slate header, compact labels, tabular numeric values, and a visible horizontal scroll area when required. Match rows expose the full row as a keyboard-focusable review target.

**Review dialog** uses a sticky match masthead and groups the lane matchup, draft sequence, swap outcome, objectives, scoreboard, and timeline evidence into clearly separated sections.

**Settings** separates current League/collector status, editable preferences, and local storage paths. Unsaved changes and save feedback are visible beside the relevant controls.

## Do's and Don'ts

### Do:
- **Do** put accepted-swap and comparison win rates with their known-result sample counts.
- **Do** use mint for the swapped-to ally and coral for the lane opponent in timeline charts.
- **Do** preserve English and Brazilian Portuguese, local storage behavior, and Tauri affordances.
- **Do** keep a keyboard-visible focus ring on actionable controls and match rows.

### Don't:
- **Don't** present observational comparisons as causal proof that a swap created a result.
- **Don't** hide sample counts or silently substitute missing values with zero.
- **Don't** use the same color for ally and enemy timeline series.
- **Don't** require a network font or service for the interface to render.
