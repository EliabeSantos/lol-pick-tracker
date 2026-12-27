import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import MatchHistoryPage from './MatchHistoryPage'
import { coreRequest } from '../services/coreClient'
import type { MatchPage, MatchReview, MatchSummary } from '../types/core'

vi.mock('../services/coreClient', () => ({
  coreRequest: vi.fn(),
}))

const mockedRequest = vi.mocked(coreRequest)

class MockIntersectionObserver {
  static instances: MockIntersectionObserver[] = []
  readonly root: Element | Document | null = null
  readonly rootMargin: string
  readonly thresholds: readonly number[] = [0]
  private readonly callback: IntersectionObserverCallback
  private readonly targets = new Set<Element>()

  constructor(callback: IntersectionObserverCallback, options?: IntersectionObserverInit) {
    this.callback = callback
    this.rootMargin = options?.rootMargin ?? ''
    MockIntersectionObserver.instances.push(this)
  }

  observe(target: Element) {
    this.targets.add(target)
  }

  unobserve(target: Element) {
    this.targets.delete(target)
  }

  disconnect() {
    this.targets.clear()
  }

  takeRecords(): IntersectionObserverEntry[] {
    return []
  }

  trigger(isIntersecting = true) {
    if (this.targets.size === 0) return
    const entries = [...this.targets].map((target) => {
      const rect = target.getBoundingClientRect()
      return {
        isIntersecting,
        target,
        intersectionRatio: isIntersecting ? 1 : 0,
        boundingClientRect: rect,
        intersectionRect: rect,
        rootBounds: null,
        time: 0,
      } as IntersectionObserverEntry
    })
    this.callback(entries, this as unknown as IntersectionObserver)
  }
}

function latestObserver(): MockIntersectionObserver {
  const observer = MockIntersectionObserver.instances.at(-1)
  if (!observer) throw new Error('Expected an IntersectionObserver instance')
  return observer
}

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

const NEXT_PAGE_MATCH: MatchSummary = {
  match_id: 3,
  riot_match_id: 'EUW1-2222222222',
  started_at: '2026-04-30T18:00:00+00:00',
  queue_id: 420,
  user_position: 'MID',
  user_champion_id: 99,
  opponent_champion_id: 98,
  swap_status: 'none',
  player_win: false,
}

const SECOND_PAGE: MatchPage = {
  items: [NEXT_PAGE_MATCH],
  total: 25,
  page: 2,
  page_size: 10,
  pages: 3,
  notice: null,
}

const FILTERED_PAGE: MatchPage = {
  items: [
    {
      ...NEXT_PAGE_MATCH,
      match_id: 9,
      riot_match_id: 'EUW1-9999999999',
      user_champion_id: 77,
      swap_status: 'accepted',
    },
  ],
  total: 1,
  page: 1,
  page_size: 10,
  pages: 1,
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
  patch_version: '26.12',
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
    swap_partner: {
      participant_id: 2,
      team_id: 200,
      team_position: 'TOP',
      champion_id: 10,
      is_user: false,
      metrics: {
        gold: metricPoints([2300, 4800]),
        current_gold: metricPoints([200, 350]),
        xp: metricPoints([1750, 3400]),
        level: metricPoints([4, 6]),
        cs: metricPoints([22, 46]),
        kills: metricPoints([0, 2]),
        deaths: metricPoints([1, 1]),
        assists: metricPoints([1, 3]),
        wards_placed: metricPoints([1, 2]),
        plates_destroyed: metricPoints([0, 1]),
        outer_towers_destroyed: metricPoints([0, 1]),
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
        plates_destroyed: metricPoints([1, 2]),
        outer_towers_destroyed: metricPoints([1, 1]),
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
  MockIntersectionObserver.instances = []
  vi.stubGlobal('IntersectionObserver', MockIntersectionObserver)
})

afterEach(() => {
  vi.unstubAllGlobals()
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

    const reviewRows = await screen.findAllByRole('row', { name: /Open review for match/ })
    await user.click(reviewRows[0])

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

    const reviewRows = await screen.findAllByRole('row', { name: /Open review for match/ })
    await user.click(reviewRows[0])

    expect(await screen.findByRole('heading', { name: 'Swap timeline' })).toBeInTheDocument()
    expect(screen.getByText('Compared enemy')).toBeInTheDocument()
    expect(screen.getAllByRole('img')).toHaveLength(11)
    expect(document.querySelectorAll('.timeline-chart')).toHaveLength(11)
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

  it('loads the next page when the scroll sentinel intersects', async () => {
    mockedRequest.mockImplementation(async (method, payload) => {
      if (method !== 'matches.list') throw new Error(`unexpected method: ${method}`)
      return ((payload as { page?: number }).page === 2 ? SECOND_PAGE : SEEDED_PAGE) as never
    })
    render(<MatchHistoryPage />)

    await screen.findByRole('table')
    const sentinel = await screen.findByTestId('history-sentinel')
    expect(within(sentinel).getByRole('button', { name: 'Load more matches' })).toBeInTheDocument()

    act(() => latestObserver().trigger())

    await waitFor(() => {
      expect(mockedRequest).toHaveBeenLastCalledWith(
        'matches.list',
        expect.objectContaining({ page: 2, page_size: 10 }),
      )
    })
    expect(await screen.findByTitle('EUW1-2222222222')).toBeInTheDocument()
    expect(screen.getByTitle('EUW1-1234567890')).toBeInTheDocument()
    expect(within(screen.getByRole('table')).getAllByRole('row')).toHaveLength(4)
  })

  it('keeps loaded rows visible while the next page is loading', async () => {
    let resolvePageTwo: (page: MatchPage) => void = () => {}
    const pageTwo = new Promise<MatchPage>((resolve) => {
      resolvePageTwo = resolve
    })
    mockedRequest.mockImplementation((method, payload) => {
      if (method !== 'matches.list') return Promise.reject(new Error(`unexpected method: ${method}`))
      return (payload as { page?: number }).page === 2 ? pageTwo : Promise.resolve(SEEDED_PAGE)
    })
    render(<MatchHistoryPage />)

    await screen.findByRole('table')
    await screen.findByTestId('history-sentinel')
    act(() => latestObserver().trigger())

    expect(await screen.findByText('Loading more matches…')).toBeInTheDocument()
    expect(screen.getByTitle('EUW1-1234567890')).toBeInTheDocument()
    expect(
      mockedRequest.mock.calls.filter(([, payload]) => (payload as { page?: number }).page === 2),
    ).toHaveLength(1)

    await act(async () => {
      resolvePageTwo(SECOND_PAGE)
      await pageTwo
    })

    expect(await screen.findByTitle('EUW1-2222222222')).toBeInTheDocument()
    expect(screen.queryByText('Loading more matches…')).not.toBeInTheDocument()
  })

  it('resets to the first page and replaces rows when filters change', async () => {
    mockedRequest.mockImplementation(async (method, payload) => {
      if (method !== 'matches.list') throw new Error(`unexpected method: ${method}`)
      const request = payload as { page?: number; swap_status?: string }
      if (request.swap_status === 'accepted') return FILTERED_PAGE as never
      return (request.page === 2 ? SECOND_PAGE : SEEDED_PAGE) as never
    })
    const user = userEvent.setup()
    render(<MatchHistoryPage />)

    await screen.findByRole('table')
    await screen.findByTestId('history-sentinel')
    act(() => latestObserver().trigger())
    expect(await screen.findByTitle('EUW1-2222222222')).toBeInTheDocument()

    await user.selectOptions(screen.getByLabelText('Filter by swap status'), 'accepted')

    expect(mockedRequest).toHaveBeenLastCalledWith(
      'matches.list',
      expect.objectContaining({ swap_status: 'accepted', page: 1 }),
    )
    // Champion labels resolve from asynchronously loaded game data, so assert
    // the filtered match by its stable Riot match id instead of the raw champ id.
    expect(await screen.findByTitle('EUW1-9999999999')).toBeInTheDocument()
    expect(screen.queryByTitle('EUW1-1234567890')).not.toBeInTheDocument()
    expect(screen.queryByTitle('EUW1-2222222222')).not.toBeInTheDocument()
    expect(screen.getByText('End of history · 1 match')).toBeInTheDocument()
  })

  it('shows an end-of-list message when all matches are loaded', async () => {
    mockedRequest.mockResolvedValue({ ...SEEDED_PAGE, total: 2, pages: 1 })
    render(<MatchHistoryPage />)

    expect(await screen.findByText('End of history · 2 matches')).toBeInTheDocument()
    expect(screen.queryByTestId('history-sentinel')).not.toBeInTheDocument()
  })

  it('retries a failed next page without discarding loaded rows', async () => {
    let pageTwoAttempts = 0
    mockedRequest.mockImplementation(async (method, payload) => {
      if (method !== 'matches.list') throw new Error(`unexpected method: ${method}`)
      if ((payload as { page?: number }).page === 2) {
        pageTwoAttempts += 1
        if (pageTwoAttempts === 1) throw new Error('page 2 failed')
        return SECOND_PAGE as never
      }
      return SEEDED_PAGE as never
    })
    const user = userEvent.setup()
    render(<MatchHistoryPage />)

    await screen.findByRole('table')
    await screen.findByTestId('history-sentinel')
    act(() => latestObserver().trigger())

    expect(await screen.findByRole('alert')).toHaveTextContent('page 2 failed')
    expect(screen.getByTitle('EUW1-1234567890')).toBeInTheDocument()
    expect(screen.queryByTitle('EUW1-2222222222')).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Try again' }))

    expect(await screen.findByTitle('EUW1-2222222222')).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    expect(pageTwoAttempts).toBe(2)
  })

  it('offers a load-more button when IntersectionObserver is unavailable', async () => {
    vi.stubGlobal('IntersectionObserver', undefined)
    mockedRequest.mockImplementation(async (method, payload) => {
      if (method !== 'matches.list') throw new Error(`unexpected method: ${method}`)
      return ((payload as { page?: number }).page === 2 ? SECOND_PAGE : SEEDED_PAGE) as never
    })
    const user = userEvent.setup()
    render(<MatchHistoryPage />)

    await screen.findByRole('table')
    await user.click(await screen.findByRole('button', { name: 'Load more matches' }))

    expect(await screen.findByTitle('EUW1-2222222222')).toBeInTheDocument()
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
