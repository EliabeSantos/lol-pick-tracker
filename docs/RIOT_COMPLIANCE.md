# Riot Integration & Compliance Notes

This document records what is known, what is assumed, and what must be
researched **before** any automatic swap-request detection is implemented.

> Status: **milestone 1 ships interfaces only.** No Riot endpoint is called, no
> League client session is read, no game memory is touched.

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
* use the client's local API **only** where Riot's terms permit and only after
  the research below is completed and reviewed;
* store data locally and let the user export/delete it.

## 2. The two integrations (kept separate on purpose)

| | Riot REST API | LCU (League Client Update) |
| --- | --- | --- |
| Code | `pick_tracker/integrations/riot_api.py` | `pick_tracker/integrations/lcu.py` |
| Purpose | historical match data (post-game) | champion-select/session data (live) |
| Transport | HTTPS, api.riotgames.com | loopback `127.0.0.1:<port>` (REST + WebSocket) |
| Auth | `X-Riot-Token` API key (env `RIOT_API_KEY`) | basic auth with the lockfile password |
| Availability | remote, rate-limited, requires key | only while the League client runs |
| Status | interface + honest `IntegrationUnavailable` | lockfile parsing/probe implemented; client calls are stubs |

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

## 3. Why detection is NOT implemented yet — open research questions

Detecting *pick-order swap requests* specifically is **not a documented,
stable interface**. Before writing any detector, the following must be
answered and recorded here with sources:

1. **Where does a swap request live in the champ-select session?**
   The LCU exposes `/lol-champ-select/v1/session` (REST) and
   `OnJsonApiEvent` (WebSocket). The session contains an `actions` array
   (pick/ban/assign) and historically a `trades` array (champion trades).
   Which structure represents a *pick-order* swap between two players, in the
   current client version?
2. **Is there a dedicated event?** Does the WebSocket stream emit a specific
   event name when a swap is proposed, accepted or declined — or must the
   session snapshot be diffed between polls?
3. **What are the exact field names and enums** for "requested by", "target",
   "state" (proposed/accepted/declined) in the current patch? They have
   changed between patches before.
4. **When is the request destroyed?** Requests may disappear on resolution,
   which would make a *state-diff* approach mandatory (record on appearance,
   resolve on disappearance).
5. **Does the session expose pick order** (the draft position) explicitly, or
   must it be inferred from the action order?
6. **Rate/stability**: what polling interval is safe, and how does the client
   behave across reconnects or dodges?

Research method (planned): run the client, capture session snapshots
manually with the user's consent, compare them against observed in-client
behaviour, and only then design the collector. Nothing is assumed today.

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
| `LcuCollector` | starts in **passive mode**, emits nothing, reports `detail` honestly | `collectors/lcu.py` |
| Settings page | shows "League client detected / not detected" from the lockfile probe | `SettingsPage.test.tsx` |

## 6. Decision log

| Date | Decision |
| --- | --- |
| 2026-12-19 | Milestone 1: interfaces + lockfile probe only; no detection, no HTTP calls. Documented as research-gated. |
| 2026-12-19 | Explicitly excluded: memory reading, packet interception, security bypass — permanently. |
| 2026-12-19 | Win-rate/statistics features are computed solely from locally recorded data, independent of Riot availability. |
| 2026-12-19 | Lockfile discovery also scans Windows drives mounted under `/mnt` so WSL dev runs detect the client honestly. LCU API access still requires a native Windows run (loopback only). |
