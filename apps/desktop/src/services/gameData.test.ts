import { beforeEach, describe, expect, it, vi } from 'vitest'

const VERSIONS = ['16.24.1']
const CHAMPIONS = {
  data: {
    LeeSin: { key: '64', name: 'Lee Sin', image: { full: 'LeeSin.png' } },
    Ahri: { key: '103', name: 'Ahri', image: { full: 'Ahri.png' } },
  },
}
const ITEMS = { data: { '3078': { name: 'Trinity Force', image: { full: '3078.png' } } } }
const QUEUES = [
  { id: 420, name: 'Ranked Solo/Duo' },
  { id: 0, name: 'Custom' },
]

function successFetch() {
  return vi.fn((url: string) => {
    const body = url.includes('versions.json')
      ? VERSIONS
      : url.includes('champion.json')
        ? CHAMPIONS
        : url.includes('item.json')
          ? ITEMS
        : QUEUES
    return Promise.resolve({ ok: true, json: () => Promise.resolve(body) })
  })
}

beforeEach(() => {
  localStorage.clear()
  vi.resetModules() // fresh module state (cache + request bookkeeping) per test
})

describe('gameData', () => {
  it('loads names, icons and queue names from the CDNs', async () => {
    vi.stubGlobal('fetch', successFetch())
    const gameData = await import('./gameData')

    await gameData.ensureGameData()

    expect(gameData.championInfo(64)).toEqual({
      name: 'Lee Sin',
      icon: 'https://ddragon.leagueoflegends.com/cdn/16.24.1/img/champion/LeeSin.png',
    })
    expect(gameData.itemInfo(3078)).toEqual({
      name: 'Trinity Force',
      icon: 'https://ddragon.leagueoflegends.com/cdn/16.24.1/img/item/3078.png',
    })
    expect(gameData.queueName(420)).toBe('Ranked Solo/Duo')
    expect(gameData.queueName(0)).toBeNull() // placeholder queues are dropped
  })

  it('returns null for unknown or missing ids', async () => {
    vi.stubGlobal('fetch', successFetch())
    const gameData = await import('./gameData')
    await gameData.ensureGameData()

    expect(gameData.championInfo(999999)).toBeNull()
    expect(gameData.championInfo(null)).toBeNull()
    expect(gameData.championInfo(undefined)).toBeNull()
    expect(gameData.itemInfo(999999)).toBeNull()
    expect(gameData.queueName(null)).toBeNull()
  })

  it('keeps the raw-id fallback when the network fails', async () => {
    vi.stubGlobal('fetch', vi.fn(() => Promise.reject(new Error('offline'))))
    const gameData = await import('./gameData')

    await expect(gameData.ensureGameData()).resolves.toBeUndefined()

    expect(gameData.championInfo(64)).toBeNull()
    expect(gameData.itemInfo(3078)).toBeNull()
    expect(gameData.queueName(420)).toBeNull()
  })

  it('serves cached data immediately without hitting the network', async () => {
    localStorage.setItem(
      'pick-tracker:game-data:v1',
      JSON.stringify({
        version: '16.24.1',
        champions: [[64, { name: 'Lee Sin', icon: '/cached.png' }]],
        items: [],
        queues: [[420, 'Ranked Solo/Duo']],
      }),
    )
    const gameData = await import('./gameData')

    expect(gameData.championInfo(64)).toEqual({ name: 'Lee Sin', icon: '/cached.png' })
    expect(gameData.queueName(420)).toBe('Ranked Solo/Duo')
  })

  it('does not re-check the patch version on every mount', async () => {
    const fetchMock = successFetch()
    vi.stubGlobal('fetch', fetchMock)
    const gameData = await import('./gameData')

    await gameData.ensureGameData()
    const callsAfterFirst = fetchMock.mock.calls.length
    await gameData.ensureGameData()

    expect(fetchMock.mock.calls.length).toBe(callsAfterFirst)
  })
})
