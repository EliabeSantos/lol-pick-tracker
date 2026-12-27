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
Make the observed result clear, then expose the match and lane evidence behind it.

## Proof
Local swap events, final pick order, lane comparisons at 10/15/20 minutes, match results, and sample counts already exposed by the app.

## Constraints
Preserve all current functions, data, local storage, English/Brazilian Portuguese behavior, and Windows/Tauri affordances. Keep comparisons observational. Do not invent causal claims or fabricated evidence. Keep fonts available offline.

## Direction contract

**THESIS:** Rebuild the desktop app as a night match lab with an evidence board, not the existing card dashboard.

**OWN-WORLD:** Carry the site's deep petrol ink, coral mark, mint evidence, and Space Grotesk/DM Sans typography into a much darker desktop canvas. Replace the sidebar with a full-width top masthead. Use flat data regions and rule-led tables; reserve coral for active actions and mint for the ally.

**STORY:** The player sees team results for accepted swaps against the comparison group with known-result sample counts, then opens route checkpoints, match reviews, or broader draft context. Local collector status and settings remain easy to find.

**FIRST VIEWPORT:** Place a branded top bar above a large page title and one wide, petrol comparison board. Put the accepted and comparison rates in two open columns separated by a rule, with the observed delta and sample counts in view. Recent matches and secondary totals follow below.

**FORM:** seed: none (pinned) — “faça ele completamente novo ... usar o template que você criou para nosso site como ideia ... foque em cores mais escuras”.

**FINISH:** unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
