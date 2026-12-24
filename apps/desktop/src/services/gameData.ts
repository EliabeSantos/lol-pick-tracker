/**
 * Static game data (champions, items, queues) resolved from Riot's public
 * CDNs at runtime.
 *
 * The data is fetched once per patch, cached in localStorage keyed by the
 * current Data Dragon version, and revalidated when a new patch ships. Every
 * helper degrades gracefully: without network access the UI keeps rendering
 * the raw ids it had before this module existed.
 */
import { useEffect, useSyncExternalStore } from 'react'

const DDRAGON = 'https://ddragon.leagueoflegends.com'
const QUEUES_URL =
  'https://raw.communitydragon.org/latest/plugins/rcp-be-lol-game-data/global/default/v1/queues.json'
const STORAGE_KEY = 'pick-tracker:game-data:v1'
/** How long a successful version check is trusted before revalidating. */
const VERSION_CHECK_MS = 15 * 60 * 1000

export interface GameImage {
  name: string
  icon: string
}

export interface GameDataState {
  ready: boolean
  version: string | null
  champions: ReadonlyMap<number, GameImage>
  items: ReadonlyMap<number, GameImage>
  queues: ReadonlyMap<number, string>
}

interface CachedGameData {
  version: string
  champions: [number, GameImage][]
  items: [number, GameImage][]
  queues: [number, string][]
}

/** A Data Dragon champion entry; `key` is the numeric champion id. */
interface DDragonChampion {
  key: string
  name: string
  image: { full: string }
}

/** A Data Dragon item entry; the map key is the numeric item id. */
interface DDragonItem {
  name: string
  image: { full: string }
}

const EMPTY: GameDataState = {
  ready: false,
  version: null,
  champions: new Map(),
  items: new Map(),
  queues: new Map(),
}

function readCache(): GameDataState {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (!raw) return EMPTY
    const cached = JSON.parse(raw) as CachedGameData
    if (!cached.version) return EMPTY
    return {
      ready: true,
      version: cached.version,
      champions: new Map(cached.champions),
      items: new Map(cached.items),
      queues: new Map(cached.queues),
    }
  } catch {
    return EMPTY
  }
}

let state: GameDataState = readCache()
let inflight: Promise<void> | null = null
let lastVersionCheckAt = 0
const listeners = new Set<() => void>()

function publish(next: GameDataState): void {
  state = next
  for (const listener of listeners) listener()
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener)
  return () => {
    listeners.delete(listener)
  }
}

async function fetchJson<T>(url: string): Promise<T> {
  const response = await fetch(url)
  if (!response.ok) throw new Error(`${url} responded ${response.status}`)
  return (await response.json()) as T
}

/**
 * Load (or refresh) the static data. Safe to call on every mount: concurrent
 * calls share one request and a fresh version check only happens every 15
 * minutes while the current patch is already loaded.
 */
export function ensureGameData(): Promise<void> {
  inflight ??= refresh().finally(() => {
    inflight = null
  })
  return inflight
}

async function refresh(): Promise<void> {
  try {
    const now = Date.now()
    if (state.ready && now - lastVersionCheckAt < VERSION_CHECK_MS) return
    const versions = await fetchJson<string[]>(`${DDRAGON}/api/versions.json`)
    const version = versions[0]
    if (!version) return
    lastVersionCheckAt = now
    if (state.ready && state.version === version) return

    const [champions, items, queues] = await Promise.all([
      fetchJson<{ data: Record<string, DDragonChampion> }>(
        `${DDRAGON}/cdn/${version}/data/en_US/champion.json`,
      ),
      fetchJson<{ data: Record<string, DDragonItem> }>(
        `${DDRAGON}/cdn/${version}/data/en_US/item.json`,
      ),
      fetchJson<Array<{ id: number; name: string }>>(QUEUES_URL),
    ])

    const championMap = new Map<number, GameImage>()
    for (const entry of Object.values(champions.data)) {
      const id = Number(entry.key)
      if (Number.isFinite(id)) {
        championMap.set(id, {
          name: entry.name,
          icon: `${DDRAGON}/cdn/${version}/img/champion/${entry.image.full}`,
        })
      }
    }

    const itemMap = new Map<number, GameImage>()
    for (const [key, entry] of Object.entries(items.data)) {
      const id = Number(key)
      if (Number.isFinite(id)) {
        itemMap.set(id, {
          name: entry.name,
          icon: `${DDRAGON}/cdn/${version}/img/item/${entry.image.full}`,
        })
      }
    }

    const queueMap = new Map<number, string>()
    for (const queue of queues) {
      if (queue.id > 0 && queue.name && !queueMap.has(queue.id)) {
        queueMap.set(queue.id, queue.name)
      }
    }

    publish({ ready: true, version, champions: championMap, items: itemMap, queues: queueMap })

    try {
      const cached: CachedGameData = {
        version,
        champions: [...championMap],
        items: [...itemMap],
        queues: [...queueMap],
      }
      localStorage.setItem(STORAGE_KEY, JSON.stringify(cached))
    } catch {
      // Storage may be unavailable (private mode / quota) — cache is optional.
    }
  } catch {
    // Offline or a CDN hiccup: keep whatever we already have and let the
    // components render their raw-id fallback.
  }
}

/** Subscribe to data updates and kick off the initial load. */
export function useGameData(): GameDataState {
  useEffect(() => {
    void ensureGameData()
  }, [])
  return useSyncExternalStore(subscribe, () => state, () => state)
}

export function championInfo(id: number | null | undefined): GameImage | null {
  if (id === null || id === undefined) return null
  return state.champions.get(id) ?? null
}

export function itemInfo(id: number | null | undefined): GameImage | null {
  if (id === null || id === undefined) return null
  return state.items.get(id) ?? null
}

export function queueName(id: number | null | undefined): string | null {
  if (id === null || id === undefined) return null
  return state.queues.get(id) ?? null
}
