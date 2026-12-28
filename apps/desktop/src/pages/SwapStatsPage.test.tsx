import { beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import SwapStatsPage from './SwapStatsPage'
import { coreRequest } from '../services/coreClient'
import type { DraftStats, PositionStats, SwapStats } from '../types/core'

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
  known_results_when_accepted: 0,
  known_results_when_rejected: 0,
  known_results_without_requests: 0,
  win_rate_when_accepted: 0,
  win_rate_when_rejected: 0,
  win_rate_without_requests: 0,
}

const EMPTY_POSITIONS: PositionStats = { items: [] }

const ZERO_BREAKDOWN = { games: 0, wins: 0, win_rate: 0 }

const EMPTY_DRAFT: DraftStats = {
  position_win_rates: [],
  pick_order_stats: [],
  weekday_win_rates: [],
  hour_win_rates: [],
  timing_overall: {
    before: ZERO_BREAKDOWN,
    same_phase: ZERO_BREAKDOWN,
    after: ZERO_BREAKDOWN,
  },
  timing_by_position: [],
  champion_win_rates: [],
  swap_lane_pick_impact: [],
  swap_lane_matches: [],
  swap_lane_coverage: {
    accepted_swap_matches: 0,
    with_known_result: 0,
    with_resolved_lane_pair: 0,
    analyzed_matches: 0,
    rejected_swap_matches: 0,
    rejected_with_known_result: 0,
    rejected_with_resolved_lane_pair: 0,
    rejected_analyzed_matches: 0,
  },
}

const SEEDED_DRAFT: DraftStats = {
  position_win_rates: [
    { position: 'SUPPORT', games: 4, wins: 3, win_rate: 0.75 },
    { position: 'BOTTOM', games: 2, wins: 1, win_rate: 0.5 },
  ],
  pick_order_stats: [
    { pick_order: 1, games: 3, wins: 2, win_rate: 0.6667 },
    { pick_order: 2, games: 1, wins: 1, win_rate: 1 },
  ],
  weekday_win_rates: [{ bucket: 0, games: 2, wins: 1, win_rate: 0.5 }],
  hour_win_rates: [
    { bucket: 20, games: 2, wins: 2, win_rate: 1 },
    { bucket: 21, games: 1, wins: 0, win_rate: 0 },
  ],
  timing_overall: {
    before: { games: 2, wins: 1, win_rate: 0.5 },
    same_phase: { games: 1, wins: 1, win_rate: 1 },
    after: { games: 1, wins: 0, win_rate: 0 },
  },
  timing_by_position: [
    {
      position: 'SUPPORT',
      before: { games: 2, wins: 1, win_rate: 0.5 },
      same_phase: { games: 1, wins: 1, win_rate: 1 },
      after: { games: 1, wins: 0, win_rate: 0 },
    },
  ],
  champion_win_rates: [{ champion_id: 43, games: 4, wins: 3, win_rate: 0.75, win_rate_ci_low: 0.301, win_rate_ci_high: 0.954 }],
  swap_lane_pick_impact: [
    {
      position: 'TOP',
    team_side: 'blue',
    queue_id: 420,
      swap_outcome: 'accepted',
      timing: 'ally_after',
      patch_version: '26.12',
      ally_champion_id: 10,
      enemy_champion_id: 103,
      games: 5,
      wins: 4,
      win_rate: 0.8,
      win_rate_ci_low: 0.375,
      win_rate_ci_high: 0.964,
      gold_lead_samples: 4,
      gold_lead_rate_15: 0.75,
      gold_lead_ci_low_15: 0.301,
      gold_lead_ci_high_15: 0.954,
      plates_samples: 4,
      avg_plates_diff_14: 0.5,
      outer_towers_samples: 4,
      avg_outer_towers_diff_20: 0.25,
      gold_samples: 4,
      avg_gold_diff_15: 420,
      cs_samples: 5,
      avg_cs_diff_15: 8.2,
      xp_samples: 4,
      avg_xp_diff_15: 115,
      checkpoints: [
        { minute: 10, gold_samples: 4, avg_gold_diff: 200, cs_samples: 4, avg_cs_diff: 5, xp_samples: 4, avg_xp_diff: 50 },
        { minute: 15, gold_samples: 4, avg_gold_diff: 420, cs_samples: 5, avg_cs_diff: 8.2, xp_samples: 4, avg_xp_diff: 115 },
        { minute: 20, gold_samples: 3, avg_gold_diff: 500, cs_samples: 3, avg_cs_diff: 10, xp_samples: 3, avg_xp_diff: 150 },
      ],
    },
  ],
  swap_lane_coverage: {
    accepted_swap_matches: 8,
    with_known_result: 7,
    with_resolved_lane_pair: 6,
    analyzed_matches: 5,
    rejected_swap_matches: 3,
    rejected_with_known_result: 2,
    rejected_with_resolved_lane_pair: 1,
    rejected_analyzed_matches: 1,
  },
  swap_lane_matches: [
    {
      riot_match_id: 'NA1-1234',
      started_at: '2026-05-01T18:00:00Z',
      queue_id: 420,
    team_side: 'blue',
      position: 'TOP',
      swap_outcome: 'accepted',
      ally_champion_id: 10,
      enemy_champion_id: 103,
      patch_version: '26.12',
      timing: 'ally_after',
      ally_pick_phase: 5,
      enemy_pick_phase: 4,
      player_win: true,
      plates_diff_14: 1,
      outer_towers_diff_20: 0,
      gold_diff_10: 200,
      gold_diff_15: 420,
      gold_diff_20: 500,
      cs_diff_10: 5,
      cs_diff_15: 8,
      cs_diff_20: 10,
      xp_diff_10: 50,
      xp_diff_15: 115,
      xp_diff_20: 150,
    },
  ],
}

function routeEmpty(): void {
  mockedRequest.mockImplementation(((method: string) => {
    if (method === 'stats.swaps') return Promise.resolve(EMPTY_SWAPS)
    if (method === 'stats.positions') return Promise.resolve(EMPTY_POSITIONS)
    if (method === 'stats.draft') return Promise.resolve(EMPTY_DRAFT)
    return Promise.reject(new Error(`unexpected method: ${method}`))
  }) as never)
}

beforeEach(() => {
  routeEmpty()
})

describe('SwapStatsPage', () => {
  it('queries swap, position and draft statistics', async () => {
    render(<SwapStatsPage />)
    expect(await screen.findByText('Total requests')).toBeInTheDocument()
    expect(mockedRequest).toHaveBeenCalledWith('stats.swaps', {})
    expect(mockedRequest).toHaveBeenCalledWith('stats.positions', {})
    expect(mockedRequest).toHaveBeenCalledWith('stats.draft', {})
  })

  it('renders zeros for an empty database', async () => {
    render(<SwapStatsPage />)
    expect(await screen.findByTestId('stat-Total requests')).toHaveTextContent('0')
    expect(screen.getByTestId('stat-Accepted')).toHaveTextContent('0')
    expect(screen.getByTestId('stat-Rejected')).toHaveTextContent('0')
    expect(screen.getByTestId('stat-Unknown outcomes')).toHaveTextContent('0')
  })

  it('shows empty states when no swap or draft data exists', async () => {
    render(<SwapStatsPage />)
    expect(await screen.findByText('No swap data yet')).toBeInTheDocument()
    expect(screen.getByText('No draft data yet')).toBeInTheDocument()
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
          known_results_when_accepted: 5,
          known_results_when_rejected: 3,
          known_results_without_requests: 4,
          win_rate_when_accepted: 0.8,
          win_rate_when_rejected: 0.3333,
          win_rate_without_requests: 0.5,
        } satisfies SwapStats)
      }
      if (method === 'stats.positions') {
        return Promise.resolve({
          items: [
            {
              position: 'TOP',
              requests: 5,
              accepted: 4,
              rejected: 1,
              unknown: 0,
              acceptance_rate: 0.8,
              known_results_when_accepted: 4,
              win_rate_when_accepted: 0.75,
            },
          ],
        } satisfies PositionStats)
      }
      return Promise.resolve(EMPTY_DRAFT)
    }) as never)

    render(<SwapStatsPage />)

    expect(await screen.findByTestId('stat-Accepted')).toHaveTextContent('6')
    const positionsRegion = screen.getByRole('region', { name: 'Position-based statistics' })
    expect(within(positionsRegion).getByRole('img', { name: 'Position-based statistics' })).toBeInTheDocument()
    const table = within(positionsRegion)
      .getAllByRole('table')
      .find((candidate) => candidate.classList.contains('data-table'))
    expect(table).toBeDefined()
    const cells = within(table!).getByRole('row', { name: /Top/ })
    expect(within(cells).getByText('Top')).toBeInTheDocument()
    expect(within(cells).getByText('5')).toBeInTheDocument()
    expect(within(cells).getByText('80.0%')).toBeInTheDocument()
  })

  it('renders draft win rates, pick order, lane timing and champion stats', async () => {
    mockedRequest.mockImplementation(((method: string) => {
      if (method === 'stats.swaps') return Promise.resolve(EMPTY_SWAPS)
      if (method === 'stats.positions') return Promise.resolve(EMPTY_POSITIONS)
      if (method === 'stats.draft') return Promise.resolve(SEEDED_DRAFT)
      return Promise.reject(new Error(`unexpected method: ${method}`))
    }) as never)

    render(<SwapStatsPage />)

    const laneRegion = await screen.findByRole('region', { name: 'Win rate by final lane' })
    const laneTable = within(laneRegion).getByRole('table')
    const supportLaneChartRow = within(laneTable).getByRole('row', { name: /Support/ })
    expect(within(supportLaneChartRow).getByText('4 games')).toBeInTheDocument()
    expect(within(supportLaneChartRow).getByText('75.0%')).toBeInTheDocument()

    const orderRegion = screen.getByRole('region', { name: 'Win rate by pick order' })
    const orderTable = within(orderRegion).getByRole('table')
    const firstPickChartRow = within(orderTable).getByRole('row', { name: /Pick 1/ })
    expect(within(firstPickChartRow).getByText('3 games')).toBeInTheDocument()
    expect(within(firstPickChartRow).getByText('66.7%')).toBeInTheDocument()

    const timingRegion = screen.getByRole('region', { name: 'Pick timing vs enemy same lane' })
    expect(within(timingRegion).getAllByText('Picked before counterpart').length).toBeGreaterThan(0)
    expect(within(timingRegion).getAllByText('Picked after counterpart').length).toBeGreaterThan(0)
    const timingTables = within(timingRegion).getAllByRole('table')
    const supportBeforeRow = within(timingTables[1]).getByRole('row', { name: /Support: Picked before counterpart/ })
    const supportSameRow = within(timingTables[1]).getByRole('row', { name: /Support: Same phase/ })
    const supportAfterRow = within(timingTables[1]).getByRole('row', { name: /Support: Picked after counterpart/ })
    expect(within(supportBeforeRow).getByText('50.0%')).toBeInTheDocument()
    expect(within(supportBeforeRow).getByText('2 games')).toBeInTheDocument()
    expect(within(supportSameRow).getByText('100.0%')).toBeInTheDocument()
    expect(within(supportAfterRow).getByText('0.0%')).toBeInTheDocument()

    const championRegion = screen.getByRole('region', { name: 'Your results by champion' })
    expect(within(championRegion).getByRole('img', { name: 'Your results by champion' })).toBeInTheDocument()
    const championTable = within(championRegion)
      .getAllByRole('table')
      .find((candidate) => candidate.classList.contains('data-table'))
    expect(championTable).toBeDefined()
    expect(within(championTable!).getByRole('row', { name: /75.0%/ })).toBeInTheDocument()
  })

  it('renders lane impact timeline charts with accepted and rejected averages', async () => {
    const draftWithRejectedMatch: DraftStats = {
      ...SEEDED_DRAFT,
      swap_lane_matches: [
        ...SEEDED_DRAFT.swap_lane_matches,
        {
          ...SEEDED_DRAFT.swap_lane_matches[0],
          riot_match_id: 'NA1-5678',
          swap_outcome: 'rejected',
          gold_diff_10: -150,
          gold_diff_15: -300,
          gold_diff_20: -450,
          cs_diff_10: -2,
          cs_diff_15: -4,
          cs_diff_20: -6,
          xp_diff_10: -20,
          xp_diff_15: -60,
          xp_diff_20: -90,
        },
      ],
    }
    mockedRequest.mockImplementation(((method: string) => {
      if (method === 'stats.swaps') return Promise.resolve(EMPTY_SWAPS)
      if (method === 'stats.positions') return Promise.resolve(EMPTY_POSITIONS)
      if (method === 'stats.draft') return Promise.resolve(draftWithRejectedMatch)
      return Promise.reject(new Error(`unexpected method: ${method}`))
    }) as never)

    render(<SwapStatsPage />)

    const laneRegion = await screen.findByRole('region', { name: 'Win rate by final lane' })
    expect(within(laneRegion).getByRole('img', { name: 'Win rate by final lane' })).toBeInTheDocument()

    const impactRegion = screen.getByRole('region', { name: 'Lane impact after an accepted swap' })
    for (const metric of ['Gold', 'CS', 'XP']) {
      expect(within(impactRegion).getByRole('img', { name: metric })).toBeInTheDocument()
    }
    const goldTable = within(impactRegion).getAllByRole('table').find((candidate) =>
      candidate.getAttribute('aria-label') === 'Gold',
    )
    expect(goldTable).toBeDefined()
    const tenMinuteRow = within(goldTable!).getByRole('row', { name: /10 min/ })
    expect(within(tenMinuteRow).getByText('+200')).toBeInTheDocument()
    expect(within(tenMinuteRow).getByText('-150')).toBeInTheDocument()
  })

  it('shows an error state when the core fails', async () => {
    mockedRequest.mockRejectedValue(new Error('core down'))
    render(<SwapStatsPage />)
    const errors = await screen.findAllByRole('alert')
    expect(errors).toHaveLength(3)
    for (const error of errors) expect(error).toHaveTextContent('core down')
  })
})
