import { describe, expect, it } from 'vitest'
import { render, screen } from '@testing-library/react'
import SwapStatsCharts from './SwapStatsCharts'
import type {
  MatchTimelineAnalysis,
  TimelineMetric,
  TimelineMetricPoint,
  TimelineParticipantSeries,
} from '../types/core'

function points(values: Array<number | null>): TimelineMetricPoint[] {
  return values.map((value, index) => ({ time_seconds: (index + 1) * 60, value }))
}

function series(
  participantId: number,
  championId: number,
  position: string,
  isUser: boolean,
  metrics: Partial<Record<TimelineMetric, Array<number | null>>>,
): TimelineParticipantSeries {
  const defaults: Record<TimelineMetric, Array<number | null>> = {
    gold: [2500, 5000],
    current_gold: [200, 350],
    xp: [1800, 3600],
    level: [4, 6],
    cs: [22, 46],
    kills: [1, 1],
    deaths: [1, 1],
    assists: [1, 1],
    wards_placed: [1, 1],
  }
  const merged = { ...defaults, ...metrics }
  const timelineMetrics = Object.fromEntries(
    Object.entries(merged).map(([metric, values]) => [metric, points(values)]),
  ) as Record<TimelineMetric, TimelineMetricPoint[]>
  return {
    participant_id: participantId,
    team_id: isUser ? 200 : 100,
    team_position: position,
    champion_id: championId,
    is_user: isUser,
    metrics: timelineMetrics,
  }
}

function timelineFixture(): MatchTimelineAnalysis {
  return {
    duration_seconds: 120,
    user: series(4, 43, 'SUPPORT', true, {}),
    comparison_target: series(7, 103, 'TOP', false, {
      gold: [2400, 4900],
      cs: [18, 39],
      kills: [1, 1],
      deaths: [2, 2],
      assists: [0, 0],
      wards_placed: [0, 1],
    }),
    swap_direction: 'incoming',
    swap_accepted: true,
    swap_partner_position: 'TOP',
    swap_partner_champion_id: 10,
    unavailable_metrics: ['damage_to_champions', 'vision_score', 'items'],
    notice: null,
  }
}

describe('SwapStatsCharts', () => {
  it('renders one time-series SVG per honest timeline metric', () => {
    render(<SwapStatsCharts timeline={timelineFixture()} />)

    expect(screen.getByRole('heading', { name: 'Swap timeline' })).toBeInTheDocument()
    expect(screen.getByText('Compared enemy')).toBeInTheDocument()
    expect(screen.getByText('Swap partner')).toBeInTheDocument()

    const charts = screen.getAllByRole('img')
    expect(charts).toHaveLength(9)
    expect(
      screen.getByRole('img', { name: 'Kills over match time: You compared with Swap partner’s lane opponent' }),
    ).toBeInTheDocument()

    const goldFigure = document.querySelector('[data-metric="Gold"]')
    expect(goldFigure).not.toBeNull()
    expect(goldFigure?.querySelectorAll('.timeline-chart__series--user path').length).toBeGreaterThan(0)
    expect(goldFigure?.querySelectorAll('.timeline-chart__series--target path').length).toBeGreaterThan(0)
    expect(goldFigure?.querySelector('.timeline-chart__series--user path')?.getAttribute('d')).toContain('L')

    expect(
      screen.getByText(
        'Damage to champions, vision score and items are not present in the LCU timeline and are not charted over time.',
      ),
    ).toBeInTheDocument()
    expect(document.querySelector('[data-metric="Damage to champions"]')).toBeNull()
    expect(document.querySelector('[data-metric="Vision score"]')).toBeNull()
    expect(document.querySelector('[data-metric="Items"]')).toBeNull()
  })

  it('breaks the line where a timeline value is unavailable instead of plotting zero', () => {
    const timeline = timelineFixture()
    timeline.user!.metrics.gold = points([2500, null, 6000])
    timeline.comparison_target!.metrics.gold = points([2400, null, 5900])
    timeline.duration_seconds = 180

    render(<SwapStatsCharts timeline={timeline} />)

    const goldFigure = document.querySelector('[data-metric="Gold"]')
    const userPaths = goldFigure?.querySelectorAll('.timeline-chart__series--user path')
    // The line is split into separate path segments around the missing frame
    // instead of connecting or plotting zero at the gap.
    expect(userPaths).toHaveLength(2)
    expect(userPaths?.[0].getAttribute('d')).toMatch(/^M /)
    expect(userPaths?.[1].getAttribute('d')).toMatch(/^M /)
    expect(goldFigure?.querySelectorAll('.timeline-chart__series--user circle')).toHaveLength(2)
  })

  it('explains when timeline data was not captured', () => {
    render(<SwapStatsCharts timeline={null} />)

    expect(
      screen.getByText(
        'Timeline data was not captured for this match yet. Time-series charts are unavailable.',
      ),
    ).toBeInTheDocument()
    expect(screen.queryByRole('img')).not.toBeInTheDocument()
  })

  it('shows the backend notice without inventing a comparison target', () => {
    const timeline = timelineFixture()
    timeline.comparison_target = null
    timeline.notice = 'swap_partner_unresolved'

    render(<SwapStatsCharts timeline={timeline} />)

    expect(
      screen.getByText('The swap partner could not be identified from the post-game scoreboard.'),
    ).toBeInTheDocument()
    expect(screen.queryByRole('img')).not.toBeInTheDocument()
  })

  it('shows an empty message when no metric values exist', () => {
    const timeline = timelineFixture()
    const empty = points([null, null])
    const emptyMetrics = Object.fromEntries(
      Object.keys(timeline.user!.metrics).map((metric) => [metric, empty]),
    ) as Record<TimelineMetric, TimelineMetricPoint[]>
    timeline.user = { ...timeline.user!, metrics: emptyMetrics }
    timeline.comparison_target = {
      ...timeline.comparison_target!,
      metrics: emptyMetrics,
    }

    render(<SwapStatsCharts timeline={timeline} />)

    expect(screen.getAllByText('No timeline values available')).toHaveLength(9)
    expect(screen.queryByRole('img')).not.toBeInTheDocument()
  })
})
