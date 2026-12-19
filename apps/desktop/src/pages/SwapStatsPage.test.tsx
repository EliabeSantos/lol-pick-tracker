import { beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import SwapStatsPage from './SwapStatsPage'
import { coreRequest } from '../services/coreClient'
import type { PositionStats, SwapStats } from '../types/core'

vi.mock('../services/coreClient', () => ({
  coreRequest: vi.fn(),
}))

const mockedRequest = vi.mocked(coreRequest)

const EMPTY_SWAPS: SwapStats = {
  total_requests: 0,
  accepted: 0,
  rejected: 0,
  unknown: 0,
  matches_with_accepted: 0,
  matches_with_rejected_only: 0,
  matches_without_requests: 0,
  win_rate_when_accepted: 0,
  win_rate_when_rejected: 0,
  win_rate_without_requests: 0,
}

const EMPTY_POSITIONS: PositionStats = { items: [] }

beforeEach(() => {
  mockedRequest.mockImplementation(((method: string) => {
    if (method === 'stats.swaps') return Promise.resolve(EMPTY_SWAPS)
    return Promise.resolve(EMPTY_POSITIONS)
  }) as never)
})

describe('SwapStatsPage', () => {
  it('queries both swap and position statistics', async () => {
    render(<SwapStatsPage />)
    expect(await screen.findByText('Total requests')).toBeInTheDocument()
    expect(mockedRequest).toHaveBeenCalledWith('stats.swaps', {})
    expect(mockedRequest).toHaveBeenCalledWith('stats.positions', {})
  })

  it('renders zeros for an empty database', async () => {
    render(<SwapStatsPage />)
    expect(await screen.findByTestId('stat-Total requests')).toHaveTextContent('0')
    expect(screen.getByTestId('stat-Accepted')).toHaveTextContent('0')
    expect(screen.getByTestId('stat-Rejected')).toHaveTextContent('0')
    expect(screen.getByTestId('stat-Unknown outcomes')).toHaveTextContent('0')
  })

  it('shows an empty state when no position data exists', async () => {
    render(<SwapStatsPage />)
    expect(await screen.findByText('No swap data yet')).toBeInTheDocument()
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
  })

  it('renders seeded statistics', async () => {
    mockedRequest.mockImplementation(((method: string) => {
      if (method === 'stats.swaps') {
        return Promise.resolve({
          ...EMPTY_SWAPS,
          total_requests: 9,
          accepted: 6,
          rejected: 3,
          matches_with_accepted: 5,
          matches_with_rejected_only: 3,
          matches_without_requests: 4,
          win_rate_when_accepted: 0.8,
          win_rate_when_rejected: 0.3333,
          win_rate_without_requests: 0.5,
        } satisfies SwapStats)
      }
      return Promise.resolve({
        items: [
          {
            position: 'TOP',
            requests: 5,
            accepted: 4,
            rejected: 1,
            unknown: 0,
            acceptance_rate: 0.8,
            win_rate_when_accepted: 0.75,
          },
        ],
      } satisfies PositionStats)
    }) as never)

    render(<SwapStatsPage />)

    expect(await screen.findByTestId('stat-Accepted')).toHaveTextContent('6')
    const table = await screen.findByRole('table')
    const cells = within(table).getAllByRole('row')[1]
    expect(within(cells).getByText('Top')).toBeInTheDocument()
    expect(within(cells).getByText('5')).toBeInTheDocument()
    expect(within(cells).getByText('80.0%')).toBeInTheDocument()
  })

  it('shows an error state when the core fails', async () => {
    mockedRequest.mockRejectedValue(new Error('core down'))
    render(<SwapStatsPage />)
    expect(await screen.findByRole('alert')).toHaveTextContent('core down')
  })
})
