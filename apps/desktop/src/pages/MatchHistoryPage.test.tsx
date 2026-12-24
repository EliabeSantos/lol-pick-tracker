import { beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import MatchHistoryPage from './MatchHistoryPage'
import { coreRequest } from '../services/coreClient'
import type { MatchPage, MatchReview } from '../types/core'

vi.mock('../services/coreClient', () => ({
  coreRequest: vi.fn(),
}))

const mockedRequest = vi.mocked(coreRequest)

const EMPTY_PAGE: MatchPage = {
  items: [],
  total: 0,
  page: 1,
  page_size: 10,
  pages: 0,
  notice: null,
}

const SEEDED_PAGE: MatchPage = {
  items: [
    {
      match_id: 1,
      riot_match_id: 'EUW1-1234567890',
      started_at: '2026-05-01T18:00:00+00:00',
      queue_id: 420,
      user_position: 'TOP',
      user_champion_id: 64,
      opponent_champion_id: 103,
      swap_status: 'accepted',
      player_win: true,
    },
    {
      match_id: 2,
      riot_match_id: 'EUW1-9876543210',
      started_at: null,
      queue_id: null,
      user_position: null,
      user_champion_id: null,
      opponent_champion_id: null,
      swap_status: 'none',
      player_win: null,
    },
  ],
  total: 25,
  page: 1,
  page_size: 10,
  pages: 3,
  notice: null,
}

const SEEDED_REVIEW: MatchReview = {
  match_id: 1,
  riot_match_id: 'EUW1-1234567890',
  started_at: '2026-05-01T18:00:00+00:00',
  ended_at: '2026-05-01T18:25:00+00:00',
  duration_seconds: 1500,
  queue_id: 420,
  game_mode: 'CLASSIC',
  player_win: true,
  participants: [],
  teams: [],
  swap_requests: [
    {
      request_direction: 'incoming',
      user_position: 'SUPPORT',
      requester_position: 'MID',
      user_original_pick_order: 7,
      requester_original_pick_order: 3,
      user_final_pick_order: 3,
      requester_final_pick_order: 7,
      user_champion_id: 43,
      counterpart_champion_id: 103,
      accepted: true,
      created_at: '2026-05-01T18:00:00+00:00',
    },
  ],
  draft_picks: [
    {
      team_side: 'enemy',
      phase_order: 2,
      slot_in_phase: 1,
      champion_id: 103,
      position_at_pick: 'TOP',
      final_position: 'TOP',
    },
    {
      team_side: 'ally',
      phase_order: 3,
      slot_in_phase: 2,
      champion_id: 10,
      position_at_pick: 'TOP',
      final_position: 'TOP',
    },
    {
      team_side: 'ally',
      phase_order: 4,
      slot_in_phase: 1,
      champion_id: 43,
      position_at_pick: 'SUPPORT',
      final_position: 'SUPPORT',
    },
    {
      team_side: 'enemy',
      phase_order: 4,
      slot_in_phase: 2,
      champion_id: 111,
      position_at_pick: 'SUPPORT',
      final_position: 'SUPPORT',
    },
  ],
}

beforeEach(() => {
  mockedRequest.mockResolvedValue(EMPTY_PAGE)
})

describe('MatchHistoryPage', () => {
  it('shows an empty state when there are no matches', async () => {
    render(<MatchHistoryPage />)
    expect(await screen.findByText('No matches yet')).toBeInTheDocument()
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
  })

  it('queries the core with default filters', async () => {
    render(<MatchHistoryPage />)
    await screen.findByText('No matches yet')
    expect(mockedRequest).toHaveBeenCalledWith(
      'matches.list',
      expect.objectContaining({ page: 1, page_size: 10, swap_status: 'any', result: 'any' }),
    )
  })

  it('renders rows returned by the core', async () => {
    mockedRequest.mockResolvedValue(SEEDED_PAGE)
    render(<MatchHistoryPage />)

    const table = await screen.findByRole('table')
    const rows = within(table).getAllByRole('row')
    // header + 2 data rows
    expect(rows).toHaveLength(3)
    // Queue column shows the friendly id; the riot id stays as a tooltip.
    expect(within(table).getByText('Ranked Solo/Duo')).toBeInTheDocument()
    expect(within(table).getByTitle('EUW1-1234567890')).toBeInTheDocument()
    expect(within(table).getByText('Accepted')).toBeInTheDocument()
    expect(within(table).getByText('Win')).toBeInTheDocument()
    expect(within(table).getByText('#64')).toBeInTheDocument()
    expect(within(table).getByText('Unknown')).toBeInTheDocument()
  })

  it('shows draft phases and lane pick timing in the review', async () => {
    const user = userEvent.setup()
    mockedRequest.mockImplementation(async (method) => {
      return (method === 'matches.list' ? SEEDED_PAGE : SEEDED_REVIEW) as never
    })
    render(<MatchHistoryPage />)

    const reviewButtons = await screen.findAllByRole('button', { name: 'Open review' })
    await user.click(reviewButtons[0])

    expect(screen.getByRole('dialog', { name: 'Match review' })).toBeInTheDocument()
    expect(await screen.findByText('Draft read')).toBeInTheDocument()
    expect(screen.getByText('Your team later')).toBeInTheDocument()
    expect(screen.getByText('Same phase')).toBeInTheDocument()
    expect(screen.getByText('Full sequence')).toBeInTheDocument()
    expect(screen.getByText('#2 · Top')).toBeInTheDocument()
    expect(screen.getByText('#3 · Top')).toBeInTheDocument()
    expect(screen.getByText((_text, element) => element?.textContent === 'Pick 7 → 3')).toBeInTheDocument()
    expect(screen.getByText((_text, element) => element?.textContent === 'Pick 3 → 7')).toBeInTheDocument()
    expect(screen.getAllByText('Accepted')).toHaveLength(3)
    expect(screen.getByText('No post-game scoreboard was captured. Draft and swap data may still be available below.')).toBeInTheDocument()
  })

  it('re-queries when the swap filter changes', async () => {
    const user = userEvent.setup()
    mockedRequest.mockResolvedValue(SEEDED_PAGE)
    render(<MatchHistoryPage />)
    await screen.findByRole('table')

    await user.selectOptions(screen.getByLabelText('Filter by swap status'), 'accepted')
    expect(mockedRequest).toHaveBeenLastCalledWith(
      'matches.list',
      expect.objectContaining({ swap_status: 'accepted', page: 1 }),
    )
  })

  it('re-queries with page 2 when paginating', async () => {
    const user = userEvent.setup()
    mockedRequest.mockResolvedValue(SEEDED_PAGE)
    render(<MatchHistoryPage />)
    await screen.findByRole('table')

    expect(screen.getByTestId('pagination-info')).toHaveTextContent('Page 1 of 3')
    await user.click(screen.getByRole('button', { name: 'Next' }))
    expect(mockedRequest).toHaveBeenLastCalledWith(
      'matches.list',
      expect.objectContaining({ page: 2 }),
    )
  })

  it('shows a notice when the position filter cannot be applied', async () => {
    mockedRequest.mockResolvedValue({
      ...EMPTY_PAGE,
      notice: 'Position filter requires a configured user PUUID in Settings; no rows matched.',
    })
    render(<MatchHistoryPage />)
    expect(await screen.findByText(/PUUID/)).toBeInTheDocument()
  })

  it('shows an error state when the core fails', async () => {
    mockedRequest.mockRejectedValue(new Error('ipc broken'))
    render(<MatchHistoryPage />)
    expect(await screen.findByRole('alert')).toHaveTextContent('ipc broken')
  })
})
