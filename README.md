# LoL Pick Tracker

A Windows desktop application that collects and analyses **League of Legends
champion-select pick-order swap requests** — how often you accept them, and
what happens to your win rate afterwards.

> **Milestone 1 status:** the foundation is in place and working — Tauri 2
> shell, React dashboard, Python core over JSON IPC, SQLite storage, statistics
> derived from real queries, and tests. **Automatic swap detection is not
> implemented yet** (research-gated, see
> [`docs/RIOT_COMPLIANCE.md`](docs/RIOT_COMPLIANCE.md)); the app is fully
> usable and honest with an empty database.

## Features (current)

* **Overview** — matches tracked, swap requests, accepted/rejected counts,
  win rate with vs. without accepted swaps (all computed from the database).
* **Match History** — filterable, paginated table with an empty state.
* **Statistics** — swap acceptance/win rates, win rate by final lane and
  champion, pick-order breakdown, and pick timing before/same phase/after
  the enemy in the same final lane.
* **Settings** — app version, League client detection (lockfile probe),
  data storage location, basic configuration.
* **Two-process architecture** — Tauri (Rust) shell owns the window and spawns
  the Python core; they talk JSON over stdin/stdout with explicit message
  types and reserved support for future async events.

## Tech stack

| Layer | Technology |
| --- | --- |
| Desktop shell | Tauri 2, Rust |
| Frontend | React 19, TypeScript (strict), Vite, Vitest, ESLint |
| Core | Python ≥ 3.12, SQLAlchemy 2, Pydantic 2, Pytest, Ruff |
| Storage | SQLite (WAL, foreign keys on) |
| Packaging | PyInstaller (core), Tauri bundler (NSIS/MSI on Windows) |

## Repository structure

```
lol-pick-tracker/
├── apps/desktop/           # Tauri 2 + React frontend (src/) and Rust shell (src-tauri/)
├── core/                   # Python core: ipc, services, database, domain, collectors
├── docs/                   # ARCHITECTURE, DATA_MODEL, DEVELOPMENT, RIOT_COMPLIANCE
├── scripts/                # icon generation and setup helpers
├── package.json            # npm workspace root — all frontend/tauri commands
└── .github/workflows/ci.yml
```

## Quick start (Windows — target platform)

Prerequisites: [Rust (rustup)](https://rustup.rs), Node.js 22+, Python 3.12+.
WebView2 ships with Windows 10/11.

```powershell
git clone <repository-url>
cd lol-pick-tracker

npm install                          # frontend dependencies
python -m venv .venv
.venv\Scripts\pip install -e "core[dev]"

npm run check                        # ruff + pytest + eslint + tsc + vitest
npm run tauri:dev                    # development run (builds the core sidecar first)
npm run tauri:build                  # NSIS + MSI installers
```

`npm run tauri:build` writes the installers to
`apps/desktop/src-tauri/target/release/bundle/` and leaves a portable pair in
`target/release/` — `lol-pick-tracker.exe` **plus** `pick-tracker-core.exe`,
which must stay in the same folder. The sidecar is built by
`npm run core:build` (PyInstaller); it runs automatically before every
`tauri:dev`/`tauri:build` on Windows.

> Run the app **natively on Windows** to detect the League client. The lockfile
> is readable from WSL too, but the LCU API only binds to the Windows loopback,
> so champ-select data requires a Windows run — see
> [`docs/RIOT_COMPLIANCE.md`](docs/RIOT_COMPLIANCE.md).

## Quick start (Ubuntu / WSL2 — development)

```bash
# 1. system packages for Tauri (once, needs sudo)
sudo apt-get install -y pkg-config libwebkit2gtk-4.1-dev libgtk-3-dev \
  librsvg2-dev libayatana-appindicator3-dev libsoup-3.0-dev \
  libjavascriptcoregtk-4.1-dev

# 2. Python environment (once)
python3 -m venv .venv && .venv/bin/pip install -e "core[dev]"
#    (if ensurepip is missing: sudo apt install python3.14-venv — see docs/DEVELOPMENT.md)

# 3. frontend dependencies (once)
npm install

# 4. run the desktop app in development mode
source ~/.cargo/env        # make cargo available in this shell
npm run tauri:dev
```

## Commands

| Command | Purpose |
| --- | --- |
| `npm run tauri:dev` | launch the desktop app in development mode |
| `npm run dev` | frontend only (Vite) |
| `npm run build` | typecheck + production frontend build |
| `npm test` | frontend tests (Vitest) |
| `npm run lint` / `npm run typecheck` | ESLint / TypeScript |
| `npm run core:test` | Python tests (pytest) |
| `npm run core:lint` | Python lint + format check (Ruff) |
| `npm run check` | run every check in one go |

Windows build (on Windows): `npm run tauri:build` — see
[`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md).

## Documentation

| Document | Contents |
| --- | --- |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | process model, IPC protocol, layering, decisions |
| [`docs/DATA_MODEL.md`](docs/DATA_MODEL.md) | schema, indexes, nullability, migration strategy |
| [`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md) | environment setup, commands, testing, packaging |
| [`docs/RIOT_COMPLIANCE.md`](docs/RIOT_COMPLIANCE.md) | integration limits, open research questions, ground rules |
| [`docs/ACCOUNT_LINKING.md`](docs/ACCOUNT_LINKING.md) | optional Riot account linking and the local-only feature boundary |
| [`docs/WEBSITE.md`](docs/WEBSITE.md) | product website, GitHub Pages deployment, and Riot site verification |

## Design principles

* Never fabricate unavailable data — missing values are `NULL`/zeros/`—`.
* stdout is protocol-only; diagnostics are structured JSON on stderr.
* Riot API and LCU are separate, typed boundaries that fail honestly.
* No memory reading, no packet interception, no security bypass — ever.
* Local data only; nothing is uploaded anywhere.

## Licence

MIT — see [`LICENSE`](LICENSE). League of Legends and Riot Games are
trademarks of Riot Games, Inc.; this project is not endorsed by Riot.
