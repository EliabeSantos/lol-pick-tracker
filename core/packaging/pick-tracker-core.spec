# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for the LoL Pick Tracker core.

Build it through ``scripts/build_core.py`` (``npm run core:build``), which
handles the virtualenv, staleness check and the Tauri sidecar naming.

Output: ``core/dist/pick-tracker-core`` (``.exe`` on Windows) - a single
console executable that speaks the JSON IPC protocol on stdin/stdout.

``console=True`` is mandatory: stdout *is* the protocol and stderr carries the
structured logs, so the binary must never be built as a windowed app.
"""

from pathlib import Path

SPEC_DIR = Path(SPECPATH)  # noqa: F821 - provided by PyInstaller at build time
REPO_ROOT = SPEC_DIR.parent.parent
SRC_DIR = REPO_ROOT / "core" / "src"

a = Analysis(
    [str(SPEC_DIR / "core_entry.py")],
    pathex=[str(SRC_DIR)],
    binaries=[],
    datas=[],
    hiddenimports=[
        # sqlalchemy resolves its dialects dynamically, so name them explicitly
        "sqlalchemy.dialects.sqlite",
        "pick_tracker",
        "pick_tracker.cli",
        "pick_tracker.collectors",
        "pick_tracker.database",
        "pick_tracker.domain",
        "pick_tracker.integrations",
        "pick_tracker.ipc",
        "pick_tracker.services",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "pydoc_data"],
    noarchive=False,
)

pyz = PYZ(a.pure)  # noqa: F821 - provided by PyInstaller at build time

exe = EXE(  # noqa: F821 - provided by PyInstaller at build time
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="pick-tracker-core",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
