# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Competitive League of Legends players who want to review whether a champion-select pick-order swap was useful to their ally and team.

## Product Purpose

LoL Pick Tracker records swap requests and post-game match data, then compares outcomes for matches with accepted swaps and relevant comparison groups. Success means players can inspect the evidence and make better informed decisions about giving or requesting a later pick.

## Positioning

The app joins locally observed champion-select swap outcomes with post-game lane and team results, so players can examine pick-order decisions using their own match history.

## Operating Context

The app runs as a Windows desktop application alongside the League client. Players use the overview, match history, swap statistics and settings screens between or after matches. The local League client and its lockfile are used for automatic swap detection.

## Capabilities and Constraints

- Records incoming and outgoing swap requests and observed responses through the local League client collector.
- Stores match, draft, scoreboard and timeline information in a local database.
- Shows aggregated outcomes, lane comparisons, pick-order analysis and match reviews.
- The app does not accept or decline swap requests on the player's behalf.
- Match results and some post-game details can be unavailable when the client or local match data does not provide them.
- The interface supports English and Brazilian Portuguese.
- Match history and performance analysis rely on locally collected data; sample sizes vary and comparisons are observational, not proof of causation.

## Brand Commitments

The product is named LoL Pick Tracker. It is a practical analysis tool for League players; interface language should describe game and pick-order concepts clearly and avoid implying that observed associations prove a swap caused a result.

## Evidence on Hand

The repository contains the React/Tauri desktop interface, local core integration, match review and statistics implementations. No user match dataset or external performance study is included as product evidence.

## Product Principles

- Put the swap decision and its evidence ahead of secondary account statistics.
- Keep the player in control; detection records observed events but does not act in champion select.
- Show sample sizes and uncertainty alongside comparisons.
- Make missing local data and client connection states understandable and actionable.
- Keep locally collected match information local.
