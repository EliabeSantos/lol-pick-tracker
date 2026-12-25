# Riot Integration & Compliance Notes

This document records the local client integration, its limitations, and the
remaining validation work for automatic swap-request detection.

> Status: read-only local LCU polling is implemented for champion-select swap
> requests. The collector never accepts or declines a request.

## 1. Ground rules (permanent)

The application will **not**:

* read League/LeagueClient process memory (no `ReadProcessMemory`, no
  injected DLLs, no memory scanners);
* intercept or sniff network packets (no packet capture, no proxying, no
  traffic manipulation);
* bypass, weaken or reuse Riot's authentication/security mechanisms;
* automate gameplay or manipulate matchmaking;
* redistribute Riot assets (art, audio, champion data) inside the app.

It **will**:

* read the local `lockfile` the League client itself writes on start-up (a
  plain local file read);
* use officially-documented REST APIs (Riot API) with the user's own API key;
* use read-only endpoints from the client's local API for swap detection;
* store data locally and let the user export/delete it.

## 2. The two integrations (kept separate on purpose)

| | Riot REST API | LCU (League Client Update) |
| --- | --- | --- |
| Code | `pick_tracker/integrations/riot_api.py` | `pick_tracker/integrations/lcu.py` |
| Purpose | historical match data (post-game) | champion-select, post-game stats, and current-summoner match history |
| Transport | HTTPS, api.riotgames.com | loopback `127.0.0.1:<port>` (REST + WebSocket) |
| Auth | `X-Riot-Token` API key (env `RIOT_API_KEY`) | basic auth with the lockfile password |
| Availability | remote, rate-limited, requires key | only while the League client runs |
| Status | interface + honest `IntegrationUnavailable` | lockfile auth and read-only local session, stats, and history requests implemented |

Keeping them separate matters: they have different auth, availability and
compliance profiles, and a failure in one must never block the other.

> **WSL limitation (important).** The `lockfile` is a plain file, so it *can*
> be read from WSL at `/mnt/c/Riot Games/League of Legends/lockfile` — that is
> how the Settings indicator detects the client during Linux development. The
> LCU **API**, however, binds to the Windows loopback only. WSL2 uses NAT
> networking by default, so `127.0.0.1` inside WSL is the VM, not Windows, and
> connections are refused. Champion-select monitoring therefore requires
> running the app **natively on Windows** (or WSL2 mirrored networking, which
> is not a supported configuration for this project).

## 3. Detection approach and remaining validation

The current community-maintained LCU schema lists dedicated pick-order swap
session endpoints and states including `RECEIVED`, `ACCEPTED`, and `DECLINED`.
The collector checks `GET /lol-gameflow/v1/gameflow-phase` first and only reads
champion-select session data when the phase is `ChampSelect`. During an active
game it reports that detection is waiting for champion select. It polls the
read-only swap endpoints and observes state transitions. Swap events seen during champion select are buffered in memory and only persisted once the game actually starts (`InProgress`/`Reconnect`), so a dodged, cancelled, or closed draft never leaves swap rows or match placeholders in the database; unfinished provisional `LCU-*` rows from older builds are removed at startup unless they belong to the game currently open in the client. See
the [LCU Swagger
schema](https://github.com/KebsCS/lcu-and-riotclient-api/blob/main/lcu/swagger.json).
This unofficial interface may change without notice.

The collector records the game ID before launch and keeps it after the client leaves the game. Finished games enter a recovery queue that is also kept when a new draft starts before recovery succeeds, and at startup stored LCU matches that have a result but no review snapshot — or whose stored review only contains a partial local-only scoreboard — are queued again. Three local sources feed it: it first reads the LCU end-of-game stats block when the post-game screen was rendered, then polls the current-summoner match-history endpoint and matches the exact game ID, and finally requests the single-game details endpoint `/lol-match-history/v1/games/{gameId}` for games that are missing from or still partial in the recent list. A history entry is only accepted as a complete review when it contains both teams; the recent list may expose only the local participant, so the single-game endpoint supplies the full ten-player scoreboard and every final lane position. From history it identifies the local participant using the current summoner ID, account ID (0 placeholders are ignored), the PUUID — resolved through the current-summoner endpoint even when a PUUID was captured during champion select — the display name, or the `isMe` flag, and builds the full review from that game entry: scoreboard, team objectives, positions, duration and the local result. When the scoreboard cannot be mapped yet, it still recovers the result alone from the participant's `stats.win` or the game-level `gameEndOfGameResult`/`gameResult`, and keeps the game queued so a later complete payload can fill in the review. This fallback does not depend on the Overview screen or the post-game UI rendering, so it also works when the League client jumps straight back to the menu instead of showing the results page. Recovery checks are throttled and retried while the game remains pending — including after the client returns to Lobby, skips a post-game phase, or opens a new draft — and each game gives up after about 15 minutes of attempts. Remakes and aborted starts (early-surrender flags or games shorter than five minutes) are discarded completely — including any swap row collected during champion select — instead of being counted as wins or included in statistics; legacy remake rows are removed at startup. If the app or the League client is closed before any local source exposes the game, the outcome cannot be recovered until the client writes it to local match history; the next startup then retries the stored match. At startup, stored draft picks whose review snapshot already has final positions are also backfilled locally.

Live-client snapshots are still needed to validate request direction, repeat IDs, and when resolved contracts disappear. The match key uses `LCU-<gameId>` because the pregame session does not provide the final Riot match ID; post-game stats and match history are matched back to that local ID.

During champion select, the collector also records each completed `pick` action for both teams. It uses the LCU `hasSimultaneousPicks` flag: when false, multiple pick actions in one group retain their listed sequence; when true, picks in the same group share a phase and are treated as simultaneous. These picks are buffered until the game starts and discarded on a dodge/cancel. Only champion IDs, team side, phase/slot, cell slot, and role labels are retained—no player names, PUUIDs, or account IDs are added to the draft-pick records. The post-game scoreboard enriches picks with final lane positions for lane-level pick-order comparisons. Bans are not collected.


## 4. Compliance considerations

* **Terms of Service / Developer Terms**: Riot's developer terms allow using
  the public API within rate limits and prohibit reverse engineering of the
  client. The LCU API is an *unofficially supported* local interface: using it
  is common practice in community tools, but it offers **no stability or
  support guarantee**, and Riot may change or restrict it at any time.
  Community tools (Porofessor, Blitz, op.gg, etc.) use similar local-client
  access; this project must still be reviewed against the current terms
  before public distribution.
* **Rate limits**: the Riot API is rate-limited per region and per key
  (development keys: 20 requests/1 s, 100/2 min). Any future HTTP client must
  implement backoff and surface throttling in the UI instead of retrying
  aggressively.
* **API keys**: read from the environment only (`RIOT_API_KEY`), never stored
  in the database, never committed (`.gitignore` covers `.env*`). A production
  build should route requests through the user's own key entry in Settings.
* **Personal data**: PUUIDs and match history are personal data of the player.
  Everything is stored locally; no telemetry exists in this codebase.
* **Redistribution**: the MIT licence covers *our* code only — not Riot's
  assets, data or marks.

## 5. What is implemented today (and tested)

| Piece | Behaviour | Test |
| --- | --- | --- |
| `parse_lockfile()` | parses `LeagueClient:<pid>:<port>:<password>:<protocol>` | `tests/test_integrations.py` |
| `probe_lockfile()` | reports client running / not running / corrupt — **no network** | same |
| `default_lockfile_path()` | `LCU_LOCKFILE` env override; first existing Windows install root (Program Files, then the Riot launcher default); Windows drives mounted under `/mnt` when running inside WSL; `None` only when no install is found | same |
| `UnavailableLcuClient` | `champ_select_session()` raises `IntegrationUnavailable` with a pointer to this doc | same |
| `UnconfiguredRiotClient` | `get_match_ids()` / `get_match()` raise `IntegrationUnavailable` | same |
| `LcuCollector` | polls read-only swap contracts, end-of-game stats, and match history; records results by exact game ID | `collectors/lcu.py` |
| Settings page | shows "League client detected / not detected" from the lockfile probe | `SettingsPage.test.tsx` |

## 6. Decision log

| Date | Decision |
| --- | --- |
| 2026-12-19 | Added read-only LCU poller and collector-to-database lifecycle wiring; live-client field semantics still need validation. |
| 2026-12-19 | Explicitly excluded: memory reading, packet interception, security bypass — permanently. |
| 2026-12-19 | Win-rate/statistics features are computed solely from locally recorded data, independent of Riot availability. |
| 2026-12-19 | Lockfile discovery also scans Windows drives mounted under `/mnt` so WSL dev runs detect the client honestly. LCU API access still requires a native Windows run (loopback only). |
