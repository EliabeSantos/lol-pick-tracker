# pick-tracker-core

Python core of **LoL Pick Tracker**: owns the SQLite database, statistics and
the (future) collection pipeline. Runs as a child process of the Tauri desktop
shell and speaks newline-delimited JSON over stdin/stdout.

## Quick start

```bash
# from the repository root
.venv/bin/pip install -e "core[dev]"

# run tests
.venv/bin/python -m pytest core/tests

# lint (ruff must run from core/ to pick up core/pyproject.toml)
(cd core && ../.venv/bin/ruff check src tests && ../.venv/bin/ruff format --check src tests)

# run the core standalone (IPC on stdin/stdout, logs on stderr)
printf '%s\n' '{"type":"request","id":"1","method":"system.ping","payload":{}}' \
  | .venv/bin/python -m pick_tracker
```

## Layout

| Path | Responsibility |
| --- | --- |
| `src/pick_tracker/ipc/` | wire protocol, payload validation, dispatcher, stdin/stdout loop |
| `src/pick_tracker/services/` | `Core` facade, statistics, match queries, settings, event ingestion |
| `src/pick_tracker/database/` | engine/session helpers, UTC column type, ORM models |
| `src/pick_tracker/domain/` | typed internal event contracts (no SQL, no Riot formats) |
| `src/pick_tracker/collectors/` | `Collector` interface + mock + passive LCU placeholder |
| `src/pick_tracker/integrations/` | Riot REST and LCU boundaries (interfaces, honest failures) |
| `tests/` | pytest suite (database, IPC, services, ingestion, integrations) |

See `docs/ARCHITECTURE.md`, `docs/DATA_MODEL.md` and `docs/RIOT_COMPLIANCE.md`.
