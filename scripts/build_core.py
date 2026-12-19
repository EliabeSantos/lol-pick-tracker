#!/usr/bin/env python3
"""Build the standalone Python core (PyInstaller) for the current platform.

The Tauri shell looks for ``pick-tracker-core[.exe]`` next to the application
binary.  This script produces that file and drops it where Tauri's
``bundle.externalBin`` expects it:

    apps/desktop/src-tauri/binaries/pick-tracker-core-<target-triple>[.exe]

Tauri copies it to the build output (``target/debug|release``) with the triple
stripped, and the bundler adds it next to the installed ``.exe``.

Usage (run with the project virtualenv's Python):

    python scripts/build_core.py            # build only when sources changed
    python scripts/build_core.py --force    # always rebuild

Requires the ``packaging`` extra: ``.venv/bin/pip install -e "core[packaging]"``
(it is already included in the ``dev`` extra).
"""

from __future__ import annotations

import argparse
import platform
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
CORE_SRC = REPO_ROOT / "core" / "src"
PACKAGING_DIR = REPO_ROOT / "core" / "packaging"
SPEC_FILE = PACKAGING_DIR / "pick-tracker-core.spec"
DIST_DIR = REPO_ROOT / "core" / "dist"
WORK_DIR = REPO_ROOT / "core" / "build"
BINARIES_DIR = REPO_ROOT / "apps" / "desktop" / "src-tauri" / "binaries"

SOURCE_SUFFIXES = {".py", ".spec", ".toml"}
SKIP_DIRS = {"__pycache__", ".pytest_cache"}


def target_triple() -> str:
    """Return the target triple Tauri uses to name external binaries."""
    machine = platform.machine().lower()
    arch = {
        "amd64": "x86_64",
        "x86_64": "x86_64",
        "arm64": "aarch64",
        "aarch64": "aarch64",
    }.get(machine, machine)

    if sys.platform == "win32":
        return f"{arch}-pc-windows-msvc"
    if sys.platform == "darwin":
        return f"{arch}-apple-darwin"
    return f"{arch}-unknown-linux-gnu"


def output_names() -> tuple[Path, Path]:
    """Return (pyinstaller output, Tauri sidecar copy)."""
    suffix = ".exe" if sys.platform == "win32" else ""
    frozen = DIST_DIR / f"pick-tracker-core{suffix}"
    sidecar = BINARIES_DIR / f"pick-tracker-core-{target_triple()}{suffix}"
    return frozen, sidecar


def newest_source_mtime() -> float:
    """Newest modification time across the core sources and packaging files."""
    newest = 0.0
    for root in (CORE_SRC, PACKAGING_DIR, REPO_ROOT / "core" / "pyproject.toml"):
        paths = root.rglob("*") if root.is_dir() else [root]
        for path in paths:
            if not path.is_file() or path.suffix not in SOURCE_SUFFIXES:
                continue
            if any(part in SKIP_DIRS for part in path.parts):
                continue
            newest = max(newest, path.stat().st_mtime)
    return newest


def is_stale(sidecar: Path) -> bool:
    if not sidecar.exists():
        return True
    return sidecar.stat().st_mtime < newest_source_mtime()


def run_pyinstaller() -> None:
    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--distpath",
        str(DIST_DIR),
        "--workpath",
        str(WORK_DIR),
        str(SPEC_FILE),
    ]
    print(f"[core] {' '.join(command)}")
    result = subprocess.run(command, cwd=REPO_ROOT, check=False)
    if result.returncode != 0:
        raise SystemExit(f"[core] PyInstaller failed with exit code {result.returncode}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--force",
        action="store_true",
        help="rebuild even when the existing sidecar is newer than the sources",
    )
    args = parser.parse_args(argv)

    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        raise SystemExit(
            "[core] PyInstaller is not installed. Run:\n"
            "       .venv/bin/pip install -e 'core[packaging]'   (Linux/macOS)\n"
            "       .venv\\Scripts\\pip install -e \"core[packaging]\"  (Windows)"
        ) from None

    frozen, sidecar = output_names()
    if not args.force and not is_stale(sidecar):
        print(f"[core] up to date: {sidecar.relative_to(REPO_ROOT)}")
        return 0

    run_pyinstaller()

    if not frozen.exists():
        raise SystemExit(f"[core] expected output not found: {frozen}")

    BINARIES_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copy2(frozen, sidecar)
    size_mb = sidecar.stat().st_size / (1024 * 1024)
    print(
        f"[core] built {sidecar.relative_to(REPO_ROOT)} "
        f"({size_mb:.1f} MiB, triple {target_triple()})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
