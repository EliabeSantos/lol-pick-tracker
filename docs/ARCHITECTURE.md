# Architecture

LoL Pick Tracker is a two-process desktop application: a **Tauri 2 shell**
(Rust + React) that owns the window, and a **Python core** that owns data,
statistics and (later) collection. They talk over stdin/stdout with
newline-delimited JSON.

```
┌──────────────────────────────────────────────────────────────┐
│  Tauri 2 shell (Rust)                                        │
│  ┌────────────────────────────────────────────────────────┐  │
│  │  React + TypeScript frontend                           │  │
│  │  pages → hooks/useCoreQuery → services/coreClient      │  │
│  └───────────────────────────┬────────────────────────────┘  │
│                              │ invoke("core_request")        │
│  ┌───────────────────────────▼────────────────────────────┐  │
│  │  src-tauri: core_process.rs                            │  │
│  │  - spawns/kills the Python child                       │  │
│  │  - NDJSON request/response with correlation ids        │  │
│  │  - timeout, event queue, status reporting              │  │
│  └───────────────────────────┬────────────────────────────┘  │
└──────────────────────────────┼───────────────────────────────┘
                               │ stdin / stdout  (stderr = logs)
┌──────────────────────────────▼───────────────────────────────┐
│  Python core (pick_tracker)                                  │
│  ipc/server.py → ipc/dispatcher.py → services/Core           │
│        │                                    │                 │
│        │                          ┌─────────▼──────────┐      │
│        │                          │  SQLAlchemy 2 ORM  │      │
│        │                          │  SQLite (WAL)      │      │
│        │                          └────────────────────┘      │
│  collectors/ (mock, lcu stub)  →  services/ingestion          │
│  integrations/ (riot_api, lcu) — interfaces only              │
└───────────────────────────────────────────────────────────────┘
```

## Why two processes

* Python owns everything data-related (SQLAlchemy, Pydantic, statistics). The
  UI never queries SQLite directly, so the schema can evolve behind a stable
  message contract.
* Tauri owns the window, packaging and OS integration.
* stdin/stdout was chosen over HTTP/WebSocket on purpose: no ports to manage,
  no CORS, no server lifecycle, and the child process dies with the app.
  A local HTTP server would only add failure modes without a concrete need
  (see "Decisions" below).

## IPC protocol

Defined in `core/src/pick_tracker/ipc/protocol.py` (Python, source of truth)
and mirrored by `apps/desktop/src-tauri/src/core_process.rs` (Rust).

| Direction | Shape |
| --- | --- |
| shell → core | `{"type":"request","id":"req-1","method":"stats.overview","payload":{}}` |
| core → shell | `{"type":"response","id":"req-1","ok":true,"result":{…}}` |
| core → shell | `{"type":"response","id":"req-1","ok":false,"error":{"code":"…","message":"…","details":…}}` |
| core → shell | `{"type":"event","event":"…","payload":{…}}` *(reserved, not yet emitted)* |

Rules:

* one message per line (NDJSON), UTF-8;
* **stdout carries protocol messages only** — all diagnostics go to stderr as
  JSON lines (`pick_tracker.logging_setup`);
* every request has a correlation id, so responses may arrive out of order;
* the event message type exists from day one so asynchronous notifications
  (e.g. "swap request detected") can be added without a protocol change —
  the Rust side already queues them (`CoreStatus.recordedEvents`);
* payload validation happens on the Python side with Pydantic models
  (`ipc/payloads.py`); errors come back as `invalid_params` with details.

### Methods (v0)

| Method | Payload | Result |
| --- | --- | --- |
| `system.ping` | — | `PingResult` |
| `stats.overview` | — | `OverviewStats` |
| `stats.swaps` | — | `SwapStats` |
| `stats.positions` | — | `PositionStats` |
| `stats.draft` | — | `DraftStats` |
| `matches.list` | filters + pagination | `MatchPage` |
| `settings.get` | — | `AppSettings` |
| `settings.update` | partial settings | `AppSettings` |

## Core layering

```
ipc/         protocol, dispatcher, payload models, server loop   (no SQL)
services/    Core facade, stats, match queries, settings, ingestion
database/    engine helpers, UTC timestamp type, ORM models
domain/      typed event contracts (Pydantic), no SQL, no Riot formats
collectors/  Collector ABC + mock + LCU placeholder
integrations/ Riot REST + LCU boundaries (interfaces, honest failures)
config.py    platform data directory resolution, no hardcoded paths
```

Dependency direction is one-way: `ipc → services → database/domain`,
`services → collectors/integrations`. The `ipc` package deliberately does
**not** re-export `build_dispatcher` (that would create an import cycle with
`services.core`).

## Core process lifecycle

1. Tauri `setup` calls `CoreHandle::spawn()` and stores it as managed state.
2. Resolution order for the child process:
   1. `PICK_TRACKER_CORE_CMD` — arbitrary shell command (escape hatch);
   2. `pick-tracker-core[.exe]` next to the app binary (packaged builds /
      PyInstaller output);
   3. repository checkout: `python -m pick_tracker` using `.venv`, with
      `PYTHONPATH=core/src` (development).
   If none match, the handle records the error instead of panicking — the
   window still opens and every request returns a clear message.
3. A reader thread pushes child stdout lines into a shared queue; commands
   wait on a condition variable until their id matches (10 s timeout).
4. `Drop for Inner` kills the child, so closing the app never leaves an
   orphaned Python process.

## Data flow (future collector path)

```
LCU / Riot event → collector (implements Collector) → CoreEvent (typed)
    → services/ingestion.EventIngestor → SQLAlchemy models → SQLite
    → stats/match queries → IPC → React pages
```

Today only the mock collector produces events (tests/demo). The LCU collector
is a passive placeholder; see `docs/RIOT_COMPLIANCE.md`.

## Design decisions

| Decision | Rationale |
| --- | --- |
| No FastAPI / HTTP server | Nothing in the requirements needs cross-process HTTP; stdin/stdout is simpler and cannot be reached from the network. Revisit only if a concrete requirement appears (e.g. third-party plugins). |
| No React Router | Four top-level views; local state is enough and avoids a dependency. Adding a router later is trivial. |
| No react-query | Two or three requests per page; `useCoreQuery` is ~60 lines and has no dependency cost. |
| Pydantic at the boundary | Request payloads and response DTOs are validated centrally; handlers only see typed input. |
| SQLite + `create_all` for v0 | Single-user local data, no released schema yet. Alembic becomes mandatory before the first breaking schema change (`docs/DATA_MODEL.md`). |
| Frontend never fabricates data | Missing data renders as `—` / zeros / empty states taken from real query results. |

## Known deviations from the requested structure

* `core/src/pick_tracker/config.py`, `logging_setup.py`, `cli.py`,
  `__main__.py` live at package root (not inside a subpackage) — they are
  cross-cutting entry points.
* `apps/desktop/src/utils/format.ts` and `src/test/setup.ts` were added to the
  frontend tree (shared formatting helpers and Vitest setup).
* `.github/workflows/ci.yml` was added for CI as required by the tooling
  milestone.
* `scripts/generate_icon.py` + `scripts/assets/` exist so the icon can be
  regenerated without external design tools.
