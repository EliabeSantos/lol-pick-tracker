import { describe, expect, it } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import {
  CheckpointLineChart,
  ConfidenceIntervalChart,
  GroupedRateChart,
  LineRateChart,
  RequestMixChart,
  VerticalRateChart,
} from './StatisticsCharts'

describe('StatisticsCharts', () => {
  it('renders a vertical rate chart with accessible rows and missing markers', () => {
    render(
      <VerticalRateChart
        label="Win rate by lane"
        categoryLabel="Lane"
        rows={[
          { label: 'Top', value: 0.75, games: 4 },
          { label: 'Mid', value: null, games: 0 },
        ]}
      />,
    )

    const chart = screen.getByRole('img', { name: 'Win rate by lane' })
    expect(chart.querySelectorAll('rect.stats-chart__bar')).toHaveLength(1)
    expect(chart.querySelectorAll('circle')).toHaveLength(1)

    const table = screen.getByRole('table', { name: 'Win rate by lane' })
    const topRow = within(table).getByRole('row', { name: /Top/ })
    expect(within(topRow).getByText('75.0%')).toBeInTheDocument()
    expect(within(topRow).getByText('4 games')).toBeInTheDocument()
    const midRow = within(table).getByRole('row', { name: /Mid/ })
    expect(within(midRow).getByText('—')).toBeInTheDocument()
    expect(within(midRow).getByText('0 games')).toBeInTheDocument()
  })

  it('breaks line chart segments around missing values instead of joining them', () => {
    render(
      <LineRateChart
        label="Hourly win rate"
        rows={[
          { label: '20:00', value: 0.5, games: 2 },
          { label: '21:00', value: 0.6, games: 2 },
          { label: '22:00', value: null, games: 0 },
          { label: '23:00', value: 1, games: 1 },
        ]}
      />,
    )

    const path = screen.getByRole('img', { name: 'Hourly win rate' }).querySelector('path.stats-chart__line')
    expect(path?.getAttribute('d')).toMatch(/^M/)
    expect(path?.getAttribute('d')?.match(/M/g)).toHaveLength(2)
    expect(path?.getAttribute('d')?.match(/L/g)).toHaveLength(1)
  })

  it('renders grouped series with a legend and one accessible row per series value', () => {
    render(
      <GroupedRateChart
        label="Pick timing"
        categoryLabel="Lane"
        categories={['Top', 'Support']}
        series={[
          {
            key: 'before',
            label: 'Before',
            color: 'mint',
            values: [
              { label: 'Top', value: 0.5, games: 2 },
              { label: 'Support', value: null, games: 0 },
            ],
          },
          {
            key: 'after',
            label: 'After',
            color: 'coral',
            values: [
              { label: 'Top', value: 1, games: 1 },
              { label: 'Support', value: 0, games: 1 },
            ],
          },
        ]}
      />,
    )

    expect(screen.getByRole('img', { name: 'Pick timing' })).toBeInTheDocument()
    expect(screen.getByText('Before')).toBeInTheDocument()
    expect(screen.getByText('After')).toBeInTheDocument()
    const table = screen.getByRole('table', { name: 'Pick timing' })
    expect(within(table).getByRole('row', { name: /^Top: Before/ })).toHaveTextContent('50.0%')
    expect(within(table).getByRole('row', { name: /^Support: Before/ })).toHaveTextContent('—')
    expect(within(table).getByRole('row', { name: /^Support: After/ })).toHaveTextContent('0.0%')
  })

  it('renders request mix segments and exposes the underlying rows to assistive tech', () => {
    render(
      <RequestMixChart
        label="Position statistics"
        segmentLabels={['Accepted', 'Rejected', 'Unknown outcomes']}
        rows={[
          {
            label: 'Top',
            accepted: 4,
            rejected: 1,
            unknown: 0,
            acceptanceRate: 0.8,
            winRate: 0.75,
            games: 4,
          },
        ]}
      />,
    )

    expect(screen.getByRole('img', { name: 'Position statistics' })).toBeInTheDocument()
    expect(screen.getAllByText('Accepted')).toHaveLength(2)
    const table = screen.getByRole('table', { name: 'Position statistics' })
    const row = within(table).getByRole('row', { name: /Top/ })
    expect(within(row).getByText('5')).toBeInTheDocument()
    expect(within(row).getByText('80.0%')).toBeInTheDocument()
    expect(within(row).getByText('75.0%')).toBeInTheDocument()
  })

  it('renders confidence intervals and falls back to a missing point for null values', () => {
    render(
      <ConfidenceIntervalChart
        label="Champion results"
        rows={[
          { label: 'Ahri', value: 0.75, low: 0.3, high: 0.95, games: 4 },
          { label: 'Zed', value: null, low: 0, high: 0, games: 0 },
        ]}
      />,
    )

    const chart = screen.getByRole('img', { name: 'Champion results' })
    expect(chart.querySelectorAll('circle.stats-chart__interval-point')).toHaveLength(1)
    expect(chart.querySelectorAll('line.stats-chart__interval')).toHaveLength(2)
    const table = screen.getByRole('table', { name: 'Champion results' })
    expect(within(table).getByRole('row', { name: /Ahri/ })).toHaveTextContent('75.0%')
    expect(within(table).getByRole('row', { name: /Zed/ })).toHaveTextContent('—')
  })

  it('explains when checkpoint charts have no samples', () => {
    const points = [
      { minute: 10, accepted: null, acceptedSamples: 0, rejected: null, rejectedSamples: 0 },
      { minute: 15, accepted: null, acceptedSamples: 0, rejected: null, rejectedSamples: 0 },
      { minute: 20, accepted: null, acceptedSamples: 0, rejected: null, rejectedSamples: 0 },
    ]

    render(
      <CheckpointLineChart
        label="Gold"
        points={points}
        formatValue={(value) => String(value)}
        unitLabel="Gold"
      />,
    )

    expect(
      screen.getByText('No lane timeline samples are available for these checkpoints yet.'),
    ).toBeInTheDocument()
    expect(screen.queryByRole('img')).not.toBeInTheDocument()
  })

  it('renders checkpoint series and samples', () => {
    render(
      <CheckpointLineChart
        label="Gold"
        points={[
          { minute: 10, accepted: 200, acceptedSamples: 4, rejected: -150, rejectedSamples: 2 },
          { minute: 15, accepted: 420, acceptedSamples: 4, rejected: null, rejectedSamples: 0 },
          { minute: 20, accepted: 500, acceptedSamples: 3, rejected: -400, rejectedSamples: 1 },
        ]}
        formatValue={(value) => `${value > 0 ? '+' : ''}${value}`}
        unitLabel="Gold"
      />,
    )

    const chart = screen.getByRole('img', { name: 'Gold' })
    expect(chart.querySelectorAll('path.stats-chart__line')).toHaveLength(2)
    expect(chart.querySelectorAll('circle.stats-chart__point')).toHaveLength(5)
    const table = screen.getByRole('table', { name: 'Gold' })
    const tenMinutes = within(table).getByRole('row', { name: /10 min/ })
    expect(within(tenMinutes).getByText('+200')).toBeInTheDocument()
    expect(within(tenMinutes).getByText('-150')).toBeInTheDocument()
    expect(within(tenMinutes).getByText('4 samples')).toBeInTheDocument()
    expect(within(tenMinutes).getByText('2 samples')).toBeInTheDocument()
  })
})
