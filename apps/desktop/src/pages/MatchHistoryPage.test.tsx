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
  timeline: null,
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

function reviewParticipant(
  participantId: number,
  teamId: number,
  position: string,
  championId: number,
  isUser = false,
) {
  return {
    participant_id: participantId,
    team_id: teamId,
    team_position: position,
    champion_id: championId,
    is_user: isUser,
    kills: 2,
    deaths: 1,
    assists: 3,
    cs: 150,
    gold_earned: 9000,
    damage_to_champions: 12000,
    vision_score: 20,
    wards_placed: 5,
    items: [1001, 3040],
    win: teamId === 200,
  }
}

const metricPoints = (values: number[]) =>
  values.map((value, index) => ({ time_seconds: (index + 1) * 600, value }))

const REVIEW_WITH_TIMELINE: MatchReview = {
  ...SEEDED_REVIEW,
  participants: [
    reviewParticipant(2, 200, 'TOP', 10),
    reviewParticipant(4, 200, 'SUPPORT', 43, true),
    reviewParticipant(7, 100, 'TOP', 103),
    reviewParticipant(8, 100, 'SUPPORT', 111),
  ],
  timeline: {
    duration_seconds: 1200,
    user: {
      participant_id: 4,
      team_id: 200,
      team_position: 'SUPPORT',
      champion_id: 43,
      is_user: true,
      metrics: {
        gold: metricPoints([2500, 5000]),
        current_gold: metricPoints([200, 350]),
        xp: metricPoints([1800, 3600]),
        level: metricPoints([4, 6]),
        cs: metricPoints([22, 46]),
        kills: metricPoints([0, 2]),
        deaths: metricPoints([1, 1]),
        assists: metricPoints([1, 3]),
        wards_placed: metricPoints([1, 2]),
      },
    },
    comparison_target: {
      participant_id: 7,
      team_id: 100,
      team_position: 'TOP',
      champion_id: 103,
      is_user: false,
      metrics: {
        gold: metricPoints([2400, 4900]),
        current_gold: metricPoints([180, 300]),
        xp: metricPoints([1700, 3500]),
        level: metricPoints([4, 6]),
        cs: metricPoints([18, 39]),
        kills: metricPoints([1, 1]),
        deaths: metricPoints([0, 2]),
        assists: metricPoints([0, 0]),
        wards_placed: metricPoints([0, 1]),
      },
    },
    swap_direction: 'incoming',
    swap_accepted: true,
    swap_partner_position: 'TOP',
    swap_partner_champion_id: 10,
    unavailable_metrics: ['damage_to_champions', 'vision_score', 'items'],
    notice: null,
  },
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


  it('renders timeline charts for the reviewed match comparison target', async () => {
    const user = userEvent.setup()
    mockedRequest.mockImplementation(async (method) => {
      return (method === 'matches.list' ? SEEDED_PAGE : REVIEW_WITH_TIMELINE) as never
    })
    render(<MatchHistoryPage />)

    const reviewButtons = await screen.findAllByRole('button', { name: 'Open review' })
    await user.click(reviewButtons[0])

    expect(await screen.findByRole('heading', { name: 'Swap timeline' })).toBeInTheDocument()
    expect(screen.getByText('Compared enemy')).toBeInTheDocument()
    expect(screen.getAllByRole('img')).toHaveLength(9)
    expect(document.querySelectorAll('.timeline-chart')).toHaveLength(9)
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
