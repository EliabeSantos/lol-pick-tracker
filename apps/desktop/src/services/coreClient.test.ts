import { beforeEach, describe, expect, it, vi } from 'vitest'
import { invoke } from '@tauri-apps/api/core'
import { CoreError, coreRequest, isTauriAvailable, pingCore } from './coreClient'

vi.mock('@tauri-apps/api/core', () => ({
  invoke: vi.fn(),
}))

const mockedInvoke = vi.mocked(invoke)

function enableTauri(): void {
  Object.assign(window, { __TAURI_INTERNALS__: {} })
}

beforeEach(() => {
  enableTauri()
})

describe('isTauriAvailable', () => {
  it('detects the Tauri internals bridge', () => {
    expect(isTauriAvailable()).toBe(true)
  })

  it('returns false outside Tauri', () => {
    const w = window as unknown as Record<string, unknown>
    delete w.__TAURI_INTERNALS__
    expect(isTauriAvailable()).toBe(false)
  })
})

describe('coreRequest', () => {
  it('forwards method and payload to the Tauri command', async () => {
    mockedInvoke.mockResolvedValue({ status: 'ok' })
    const result = await coreRequest<{ status: string }>('system.ping', { a: 1 })
    expect(result).toEqual({ status: 'ok' })
    expect(mockedInvoke).toHaveBeenCalledWith('core_request', {
      method: 'system.ping',
      payload: { a: 1 },
    })
  })

  it('defaults to an empty payload', async () => {
    mockedInvoke.mockResolvedValue(null)
    await coreRequest('stats.overview')
    expect(mockedInvoke).toHaveBeenCalledWith('core_request', {
      method: 'stats.overview',
      payload: {},
    })
  })

  it('wraps string rejections in a CoreError', async () => {
    mockedInvoke.mockRejectedValue('method not found')
    await expect(coreRequest('nope')).rejects.toThrow(CoreError)
    await expect(coreRequest('nope')).rejects.toThrow('method not found')
  })

  it('wraps Error rejections in a CoreError', async () => {
    mockedInvoke.mockRejectedValue(new Error('core crashed'))
    await expect(coreRequest('system.ping')).rejects.toThrow('core crashed')
  })

  it('fails with no_tauri outside the Tauri webview', async () => {
    const w = window as unknown as Record<string, unknown>
    delete w.__TAURI_INTERNALS__
    await expect(coreRequest('system.ping')).rejects.toMatchObject({ code: 'no_tauri' })
  })
})

describe('pingCore', () => {
  it('issues the system.ping method', async () => {
    mockedInvoke.mockResolvedValue({
      status: 'ok',
      version: '0.1.0',
      db_initialized: true,
      collector: 'none',
      collector_running: false,
    })
    const result = await pingCore()
    expect(result.db_initialized).toBe(true)
    expect(mockedInvoke).toHaveBeenCalledWith('core_request', {
      method: 'system.ping',
      payload: {},
    })
  })
})
