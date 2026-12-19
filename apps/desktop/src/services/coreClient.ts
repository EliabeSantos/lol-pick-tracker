/**
 * Thin client for the Python core running as a child process of Tauri.
 *
 * Every UI data point flows through `coreRequest(method, payload)` → Tauri
 * command `core_request` → stdin/stdout JSON → SQLite.  The UI never talks to
 * the database directly, and it never fabricates fallback data: if the core is
 * unavailable the caller receives a `CoreError` and renders an error state.
 */
import { invoke } from '@tauri-apps/api/core'
import type { PingResult } from '../types/core'

export class CoreError extends Error {
  readonly code: string

  constructor(message: string, code = 'core_unavailable') {
    super(message)
    this.name = 'CoreError'
    this.code = code
  }
}

/** True when running inside a Tauri webview (vs. plain browser / tests). */
export function isTauriAvailable(): boolean {
  return typeof window !== 'undefined' && '__TAURI_INTERNALS__' in window
}

export async function coreRequest<T>(
  method: string,
  payload: Record<string, unknown> = {},
): Promise<T> {
  if (!isTauriAvailable()) {
    throw new CoreError('Not running inside Tauri — core is unavailable.', 'no_tauri')
  }
  try {
    return await invoke<T>('core_request', { method, payload })
  } catch (err) {
    if (err instanceof CoreError) throw err
    const message =
      typeof err === 'string' ? err : err instanceof Error ? err.message : JSON.stringify(err)
    throw new CoreError(message, 'core_error')
  }
}

/** Ask the core for its liveness/status information. */
export function pingCore(): Promise<PingResult> {
  return coreRequest<PingResult>('system.ping')
}
