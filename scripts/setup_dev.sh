#!/usr/bin/env bash
# Bootstrap a development environment on Ubuntu/WSL2.
# Idempotent: safe to re-run.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

echo "==> Checking prerequisites"
command -v node >/dev/null || { echo "node is required (https://nodejs.org)"; exit 1; }
command -v npm >/dev/null || { echo "npm is required"; exit 1; }
command -v git >/dev/null || { echo "git is required"; exit 1; }

if ! command -v cargo >/dev/null 2>&1; then
  if [ -f "$HOME/.cargo/env" ]; then
    # shellcheck disable=SC1091
    source "$HOME/.cargo/env"
  else
    echo "==> Installing Rust (rustup, minimal profile)"
    curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y --profile minimal
    # shellcheck disable=SC1091
    source "$HOME/.cargo/env"
  fi
fi
echo "    rustc: $(rustc --version)"

if ! pkg-config --exists webkit2gtk-4.1; then
  echo "==> webkit2gtk-4.1 is missing — installing system packages (needs sudo)"
  sudo apt-get update
  sudo apt-get install -y pkg-config libwebkit2gtk-4.1-dev libgtk-3-dev \
    librsvg2-dev libayatana-appindicator3-dev libsoup-3.0-dev \
    libjavascriptcoregtk-4.1-dev
fi

echo "==> Python virtualenv"
if [ ! -x .venv/bin/python ]; then
  if python3 -m venv .venv 2>/dev/null; then
    :
  else
    echo "    python3-venv missing — bootstrapping pip without ensurepip"
    rm -rf .venv
    python3 -m venv --without-pip .venv
    curl -sSf https://bootstrap.pypa.io/get-pip.py -o /tmp/get-pip.py
    .venv/bin/python /tmp/get-pip.py
  fi
fi
.venv/bin/pip install -e "core[dev]"
echo "    $(.venv/bin/python --version) / $(.venv/bin/pip --version | cut -d' ' -f1-2)"

echo "==> Frontend dependencies"
npm install

echo
echo "Done. Next steps:"
echo "  source ~/.cargo/env        # if cargo is not on PATH yet"
echo "  npm run tauri:dev          # launch the desktop app"
echo "  npm run check              # run every lint/test check"
