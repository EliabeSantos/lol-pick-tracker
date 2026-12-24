import { describe, expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import ChampionLabel from './ChampionLabel'
import ItemIcons from './ItemIcons'

function successFetch() {
  return vi.fn((url: string) => {
    const body = url.includes('versions.json')
      ? ['16.24.1']
      : url.includes('champion.json')
        ? { data: { LeeSin: { key: '64', name: 'Lee Sin', image: { full: 'LeeSin.png' } } } }
        : url.includes('item.json')
          ? { data: { '3078': { name: 'Trinity Force', image: { full: '3078.png' } } } }
          : [{ id: 420, name: 'Ranked Solo/Duo' }]
    return Promise.resolve({ ok: true, json: () => Promise.resolve(body) })
  })
}

describe('ChampionLabel', () => {
  it('falls back to the raw id while game data is unavailable', () => {
    render(<ChampionLabel id={64} />)
    expect(screen.getByText('#64')).toBeInTheDocument()
    expect(screen.queryByRole('img')).not.toBeInTheDocument()
  })

  it('renders a placeholder when the id is unknown', () => {
    render(<ChampionLabel id={null} />)
    expect(screen.getByText('—')).toBeInTheDocument()
  })

  it('upgrades to the icon and name once the data loads', async () => {
    vi.stubGlobal('fetch', successFetch())
    const { container } = render(<ChampionLabel id={64} />)

    expect(await screen.findByText('Lee Sin')).toBeInTheDocument()
    // The icon is decorative (alt=""), so query the DOM directly.
    const icon = container.querySelector('img')
    expect(icon).not.toBeNull()
    expect(icon).toHaveAttribute(
      'src',
      'https://ddragon.leagueoflegends.com/cdn/16.24.1/img/champion/LeeSin.png',
    )
  })
})

describe('ItemIcons', () => {
  it('renders item icons with the name as tooltip', async () => {
    vi.stubGlobal('fetch', successFetch())
    render(<ItemIcons items={[3078]} />)

    const icon = await screen.findByRole('img')
    expect(icon).toHaveAttribute('alt', 'Trinity Force')
    expect(icon).toHaveAttribute('title', 'Trinity Force')
  })

  it('shows a placeholder when the player built no items', () => {
    render(<ItemIcons items={[]} />)
    expect(screen.getByText('—')).toBeInTheDocument()
  })
})
