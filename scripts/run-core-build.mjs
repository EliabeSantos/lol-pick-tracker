#!/usr/bin/env node
// Cross-platform launcher for scripts/build_core.py.
//
// Why this exists: npm scripts run with the package directory as cwd, and the
// virtualenv lives at the repository root, so a plain ".venv/bin/python" entry
// would break on Windows (and from a different cwd). Resolving everything from
// this file's own location makes `npm run core:build` work from the repository
// root, from apps/desktop and from Tauri's beforeDev/beforeBuild hooks.

import { spawnSync } from 'node:child_process'
import { existsSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const repoRoot = resolve(dirname(fileURLToPath(import.meta.url)), '..')

const candidates =
  process.platform === 'win32'
    ? ['.venv/Scripts/python.exe', '.venv/bin/python']
    : ['.venv/bin/python', '.venv/Scripts/python.exe']

let python = process.env.PICK_TRACKER_PYTHON || ''
if (!python) {
  python = candidates.map((c) => join(repoRoot, c)).find(existsSync) || ''
}

if (!python) {
  console.error('[core] no virtualenv found at .venv.')
  console.error('[core] run: python -m venv .venv && .venv/bin/pip install -e "core[dev]"')
  process.exit(1)
}

const script = join(repoRoot, 'scripts', 'build_core.py')
const result = spawnSync(python, [script, ...process.argv.slice(2)], {
  cwd: repoRoot,
  stdio: 'inherit',
})

if (result.error) {
  console.error(`[core] failed to start ${python}: ${result.error.message}`)
  process.exit(1)
}
process.exit(result.status ?? 1)
