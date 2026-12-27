---
version: 1
slug: "src-app-tsx"
primary_target: "src/App.tsx"
related_targets: []
---

# LoL Pick Tracker desktop app

## Scope
Overview, Match History and match review, Statistics, Settings, shared shell, and update/status states.

## Mode
Operate.

## Audience
Competitive League players reviewing whether a pick-order swap helped the ally in that lane and the team.

## Job
Make the swap's observed outcome understandable first, then let the player inspect the match evidence and related statistics.

## Proof
Local swap events, final pick order, lane comparisons at 10/15/20 minutes, match results, and sample counts already exposed by the app.

## Constraints
Preserve all current functions, data, local storage, English/Brazilian Portuguese behavior, and Windows/Tauri affordances. Keep comparisons observational. Do not invent causal claims or fabricated evidence. Use bundled/system fonts and clear states for incomplete local data.

## Direction contract

**THESIS:** Treat every swap as a change in lane opportunity that can be checked against the match. Refuse a wall of equally weighted KPI cards.

**OWN-WORLD:** A route-analysis board uses charcoal and mineral slate surfaces with bone text. Pick-order phases use restrained brass; ally and enemy tracks use distinct, accessible semantic colors. Repeated aligned checkpoints make its identity recognizable without labels.

**STORY:** The player first sees accepted-swap outcomes against the comparison group, with sample sizes. They can then inspect the lane matchup and checkpoints, open a match review, or move to history, broader statistics, and settings.

**FIRST VIEWPORT:** Keep a persistent compact sidebar. In Overview, place the page title above one dominant comparison: accepted swap and no accepted swap side by side, each with win rate and known-result sample count. Align the ally/enemy lane readout on one pick-phase ruler and mark 10, 15, and 20 minute checkpoints. Put secondary totals and recent matches below this comparison.

**FORM:** A route-analysis board, fifth of seven grounded directions, selected by the user. `seed:900cec3687d5a72e`.

**FINISH:** unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance

## Open decisions
None for this pass. The user approved replacing the complete visual system while preserving product functions and content.
