import { useState } from 'react'
import { championInfo, useGameData } from '../services/gameData'

interface ChampionLabelProps {
  /** Numeric champion id from the collector; null when it is unknown. */
  id: number | null | undefined
}

/**
 * Champion icon + name. Falls back to the raw id while the static data is
 * unavailable (offline / not fetched yet) and drops only the icon if the
 * image itself cannot be loaded.
 */
export default function ChampionLabel({ id }: ChampionLabelProps) {
  useGameData()
  const [iconBroken, setIconBroken] = useState(false)

  if (id === null || id === undefined) return <span className="cell-placeholder">—</span>

  const info = championInfo(id)
  if (!info) return <span className="mono">{`#${id}`}</span>
  if (iconBroken) return <span>{info.name}</span>

  return (
    <span className="champion-label">
      <img
        className="champion-label__icon"
        src={info.icon}
        alt=""
        width={22}
        height={22}
        loading="lazy"
        onError={() => setIconBroken(true)}
      />
      <span>{info.name}</span>
    </span>
  )
}
