import { useState } from 'react'
import { itemInfo, useGameData } from '../services/gameData'

function ItemIcon({ id }: { id: number }) {
  const [broken, setBroken] = useState(false)
  const info = itemInfo(id)
  if (info && !broken) {
    return (
      <img
        className="item-icons__icon"
        src={info.icon}
        alt={info.name}
        title={info.name}
        width={24}
        height={24}
        loading="lazy"
        onError={() => setBroken(true)}
      />
    )
  }
  return (
    <span className="item-icons__fallback mono" title={info?.name ?? `Item ${id}`}>
      {id}
    </span>
  )
}

/** Row of item icons with the item name as the hover tooltip. */
export default function ItemIcons({ items }: { items: number[] }) {
  useGameData()
  if (items.length === 0) return <span className="cell-placeholder">—</span>
  return (
    <span className="item-icons">
      {items.map((id) => (
        <ItemIcon key={id} id={id} />
      ))}
    </span>
  )
}
