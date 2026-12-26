# Development Guide

## Repository layout

```
lol-pick-tracker/
├── apps/desktop/            # Tauri 2 + React + TypeScript frontend
│   ├── src/                 #   components, pages, hooks, services, types
│   ├── src-tauri/           #   Rust shell: window, core process manager
│   ├── package.json         #   workspace package (@lol-pick-tracker/desktop)
│   └── vite.config.ts       #   Vite + Vitest config
├── core/                    # Python core (installed with `pip install -e`)
│   ├── src/pick_tracker/    #   ipc, services, database, domain, collectors…
│   ├── tests/               #   pytest suite
│   └── pyproject.toml       #   deps, ruff, pytest config
├── docs/                    # architecture, data model, development, compliance
├── scripts/                 # icon generation, helper scripts
├── package.json             # npm workspace root (all frontend/tauri scripts)
└── .github/workflows/ci.yml # Linux tests + Windows build validation
```

## Prerequisites

| Tool | Version used here | Notes |
| --- | --- | --- |
| Python | 3.14.4 (requires ≥ 3.12) | `python3 --version` |
| Node.js | 24.21.0 | npm 11.19.0 |
| Rust | 1.100.1 (rustup, minimal profile) | `rustc --version` |
| Tauri CLI | 2.13.1 (npm `@tauri-apps/cli`) | installed as a dev dependency |
| Linux GUI libs | webkit2gtk-4.1, gtk3, librsvg, appindicator | see below |

### Ubuntu / WSL2 system packages (once, needs sudo)

```bash
sudo apt-get install -y pkg-config libwebkit2gtk-4.1-dev libgtk-3-dev \
  librsvg2-dev libayatana-appindicator3-dev libsoup-3.0-dev \
  libjavascriptcoregtk-4.1-dev
```

### Python virtualenv

The repo uses a single root `.venv` (git-ignored):

```bash
python3 -m venv .venv            # if python3-venv is unavailable, see below
.venv/bin/pip install -e "core[dev]"
```

> **WSL note:** if `python3 -m venv` fails with *"ensurepip is not available"*,
> either `sudo apt install python3.14-venv` or bootstrap pip without sudo:
> ```bash
> python3 -m venv --without-pip .venv
> curl -sSf https://bootstrap.pypa.io/get-pip.py -o /tmp/get-pip.py
> .venv/bin/python /tmp/get-pip.py
> .venv/bin/pip install -e "core[dev]"
> ```

### Frontend dependencies

```bash
npm install          # installs the workspace root + apps/desktop dependencies
```

## Everyday commands

Run from the repository root:

| Command | What it does |
| --- | --- |
| `npm run tauri:dev` | **launch the desktop app in development mode** (starts Vite + compiles/starts the Rust shell + spawns the Python core) |
| `npm run dev` | frontend only (Vite on http://localhost:5173) |
| `npm run build` | typecheck + production frontend build → `apps/desktop/dist` |
| `npm test` | Vitest (frontend unit tests) |
| `npm run lint` | ESLint |
| `npm run typecheck` | `tsc --noEmit` (strict) |
| `npm run core:test` | pytest (Python) |
| `npm run core:lint` | ruff check + format check (Python) |
| `npm run check` | everything above in one go |

Python directly (from the repository root):

```bash
.venv/bin/python -m pytest core/tests     # run tests
.venv/bin/python -m pick_tracker          # run the core standalone (IPC on stdin/stdout)
```

Ruff needs to run from `core/` so it picks up `core/pyproject.toml`:

```bash
cd core
../.venv/bin/ruff check src tests         # lint
../.venv/bin/ruff format src tests        # format (add --check to verify)
```

### Running the core standalone (IPC smoke test)

```bash
printf '%s\n' \
  '{"type":"request","id":"1","method":"system.ping","payload":{}}' \
  '{"type":"request","id":"2","method":"stats.overview","payload":{}}' \
  | .venv/bin/python -m pick_tracker
```

Responses arrive on stdout as JSON lines; logs go to stderr.

### Visual verification (optional, X11/WSLg only)

`scripts/screenshot_window.py` captures the running app window so you can confirm
the dashboard renders and that numbers come from the database:

```bash
# WSLg runs GTK on Wayland by default; force X11 so the window is capturable
GDK_BACKEND=x11 npm run tauri:dev

.venv/bin/python scripts/screenshot_window.py /tmp/opencode/app.png
.venv/bin/python scripts/screenshot_window.py /tmp/opencode/history.png --click 120,168
```

`--click X,Y` is a window-relative click (sidebar items sit at y=121/168/215/262).
Requires `python-xlib` and `pillow` in the venv.

## Testing strategy

| Layer | Tool | Coverage |
| --- | --- | --- |
| database | pytest | schema init, idempotency, unique constraint, relationships/cascade, UTC timestamps, nullability |
| IPC | pytest | message validation, dispatcher errors, full stdin→stdout loop, malformed input |
| services | pytest | statistics (empty + seeded), match filters/pagination, settings persistence, ingestion idempotency |
| Rust shell | `cargo test` | response decoding, message classification, **live Rust↔Python roundtrip** |
| frontend | Vitest + Testing Library | dashboard empty states, real-number rendering, filters, infinite scrolling, settings save, error/retry, navigation |

Rule of thumb: statistics logic is tested against a **seeded database**; UI
tests mock only the IPC boundary (`services/coreClient`), never the database.

## Code style

* **Python** — Ruff (`ruff check`, `ruff format`), type hints everywhere,
  `from __future__ import annotations`, Pydantic at IPC boundaries.
* **TypeScript** — `strict` + `noUnusedLocals` + `noUnusedParameters`,
  `consistent-type-imports`, no `console.log` (only `warn`/`error`).
* **Rust** — `cargo fmt` before committing; keep `core_process.rs` focused on
  process/protocol concerns only.

## Packaging

### Python core (PyInstaller)

```bash
npm run core:build              # builds the sidecar (any OS, resolves .venv itself)
npm run core:build -- --force   # ignore the staleness check
```

`scripts/build_core.py` does three things:

1. builds `core/dist/pick-tracker-core[.exe]` from
   `core/packaging/pick-tracker-core.spec` — a **one-file, console** binary
   (stdout *is* the IPC protocol, stderr carries the structured logs, so it must
   never be windowed);
2. copies it to
   `apps/desktop/src-tauri/binaries/pick-tracker-core-<target-triple>[.exe]`,
   the exact name Tauri's `bundle.externalBin` resolves;
3. skips everything when the sidecar is newer than every `.py`/`.spec` source,
   so calling it before each dev/build run costs milliseconds.

`pyinstaller` comes with the `dev` extra (`pip install -e "core[dev]"`).

> **Windows:** `tauri-build` validates `bundle.externalBin` while compiling, so
> the sidecar must exist before *any* `cargo`/`tauri` command there.
> `npm run tauri:dev` and `npm run tauri:build` build it automatically through
> `beforeDevCommand`/`beforeBuildCommand`; a raw `cargo test` needs
> `npm run core:build` first (CI does exactly that).

### Windows desktop app (must be built on Windows)

```powershell
# one-time
winget install Rustlang.Rustup.MSVC
rustup default stable-x86_64-pc-windows-msvc
npm install
python -m venv .venv
.venv\Scripts\pip install -e "core[dev]"

# dev / build
npm run tauri:dev               # builds the core sidecar, then launches
npm run tauri:build             # → NSIS + MSI under
                                #   apps/desktop/src-tauri/target/release/bundle/
```

`npm run tauri:build` produces:

| Output | What it is |
| --- | --- |
| `bundle/nsis/…-setup.exe` | per-user installer (recommended) |
| `bundle/msi/…-x64.msi` | MSI installer |
| `target/release/lol-pick-tracker.exe` + `pick-tracker-core.exe` | portable pair — both files must sit in the **same folder**, that is where the shell looks for the core |

Windows-specific bundle settings live in
`apps/desktop/src-tauri/tauri.windows.conf.json` (NSIS/MSI targets, `.ico`,
WebView2 bootstrapper, per-user install, `externalBin`, and the core build
hook) and are merged automatically when building for Windows — Linux
development config stays untouched.

**Cross-compiling from WSL is not supported** for this stack (WebKitGTK vs
WebView2, MSVC toolchain). Build on Windows, or let the `windows-bundle` CI
job do it (manual dispatch → `windows-installers` + `windows-portable`
artifacts).

## CI

`.github/workflows/ci.yml`:

* `linux` — Node + Python setup, `npm run typecheck/lint/test/build`,
  `core:lint`, `core:test`, `cargo test` (includes the live IPC roundtrip);
* `windows` — `cargo check` + frontend build on `windows-latest` (validates
  the Windows Rust build without running installers);
* `windows-bundle` (manual dispatch) — full `tauri build` producing NSIS/MSI.

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| `tauri dev` fails on `webkit2gtk` | install the apt packages above |
| Window opens, cards show an error | check the terminal: the Python core failed to start; ensure `.venv` exists or set `PICK_TRACKER_CORE_CMD` |
| Settings says *League client not detected* under WSL | the client must be running: the lockfile only exists while it is. Detection reads `/mnt/c/Riot Games/League of Legends/lockfile`; set `LCU_LOCKFILE` if your install lives elsewhere |
| Settings *is* detected but champ-select data never appears | expected under WSL: the LCU API binds to the Windows loopback only, so run the app natively on Windows (see `docs/RIOT_COMPLIANCE.md`) |
| `beforeDevCommand` port conflict | Vite uses port 5173 with `strictPort`; free it or stop a previous dev server |
| `sudo: a password is required` in automation | run `sudo -v` once in your own terminal; the shell tool here has no TTY |
| Tests fail after changing models | run `ruff format src tests`, then `python -m pytest` |
| Stale build artifacts | `rm -rf apps/desktop/src-tauri/target apps/desktop/dist` |

### Useful environment variables

| Variable | Purpose |
| --- | --- |
| `PICK_TRACKER_DATA_DIR` | override the data directory (DB + settings) |
| `PICK_TRACKER_CORE_CMD` | shell command used by Tauri to start the core |
| `PICK_TRACKER_PYTHON` | python executable for development mode |
| `LCU_LOCKFILE` | path to the League client lockfile |
| `RIOT_API_KEY`, `RIOT_REGION` | Riot API credentials (never commit) |
