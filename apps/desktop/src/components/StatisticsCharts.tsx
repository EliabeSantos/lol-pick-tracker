import { useLayoutEffect, useRef, useState } from 'react'
import { formatPercent } from '../utils/format'
import { t } from '../i18n'

export interface RateChartDatum {
  label: string
  value: number | null
  games: number
}

export interface RateChartSeries {
  key: string
  label: string
  color: 'mint' | 'coral' | 'amber'
  values: RateChartDatum[]
}

export interface IntervalChartDatum extends RateChartDatum {
  low: number
  high: number
}

const chartColors = {
  mint: '#bde3d0',
  coral: '#ff7058',
  amber: '#edc479',
  grid: '#31515a',
  label: '#a9bfbb',
  paper: '#eef5f1',
  muted: '#758d8c',
}

const FALLBACK_WIDTH = 760
const rateChart = { height: 252, left: 48, right: 18, top: 20, bottom: 42 }
const gameCount = (count: number) => `${count} ${t(count === 1 ? 'common.game' : 'common.games')}`

function useChartWidth(minWidth: number) {
  const containerRef = useRef<HTMLDivElement>(null)
  const [measuredWidth, setMeasuredWidth] = useState(FALLBACK_WIDTH)

  useLayoutEffect(() => {
    const node = containerRef.current
    if (!node) return
    const measure = () => {
      const next = Math.floor(node.getBoundingClientRect().width)
      if (next > 0) setMeasuredWidth((current) => (current === next ? current : next))
    }
    measure()
    if (typeof ResizeObserver === 'undefined') {
      window.addEventListener('resize', measure)
      return () => window.removeEventListener('resize', measure)
    }
    const observer = new ResizeObserver(measure)
    observer.observe(node)
    return () => observer.disconnect()
  }, [])

  const width = Math.max(measuredWidth, minWidth)
  return { containerRef, width, scrollable: width > measuredWidth }
}

function chartClassName(scrollable: boolean, modifier?: string): string {
  return `stats-chart${modifier ? ` ${modifier}` : ''}${scrollable ? ' stats-chart--scrollable' : ''}`
}

function linePath(points: Array<{ x: number; y: number | null }>): string {
  let segmentOpen = false
  return points
    .reduce((result, point) => {
      if (point.y === null) {
        segmentOpen = false
        return result
      }
      const command = segmentOpen ? 'L' : 'M'
      segmentOpen = true
      return `${result}${command}${point.x},${point.y} `
    }, '')
    .trim()
}

/** Split a long axis caption into two balanced lines instead of letting it collide with neighbours. */
function wrapAxisLabel(label: string, maxChars: number): string[] {
  if (label.length <= maxChars) return [label]
  const words = label.split(' ')
  if (words.length === 1) return [label]
  let splitIndex = 1
  let bestScore = Number.POSITIVE_INFINITY
  for (let index = 1; index < words.length; index += 1) {
    const first = words.slice(0, index).join(' ')
    const second = words.slice(index).join(' ')
    const score = Math.max(first.length, second.length)
    if (score < bestScore) {
      bestScore = score
      splitIndex = index
    }
  }
  return [words.slice(0, splitIndex).join(' '), words.slice(splitIndex).join(' ')]
}

function ChartDataTable({ label, rows, categoryLabel }: { label: string; rows: RateChartDatum[]; categoryLabel?: string }) {
  return (
    <div className="visually-hidden">
      <table aria-label={label}>
        <thead>
          <tr>
            <th scope="col">{categoryLabel ?? t('stats.position')}</th>
            <th scope="col">{t('stats.winRate')}</th>
            <th scope="col">{t('stats.games')}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row, index) => (
            <tr key={`${row.label}-${index}`}>
              <th scope="row">{row.label}</th>
              <td>{row.value === null ? '—' : formatPercent(row.value)}</td>
              <td>{gameCount(row.games)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function ChartAxis({ width, height, plotHeight }: { width: number; height: number; plotHeight: number }) {
  const ticks = [0, 0.25, 0.5, 0.75, 1]
  return (
    <g className="stats-chart__axis" aria-hidden="true">
      {ticks.map((tick) => {
        const y = rateChart.top + (1 - tick) * plotHeight
        return (
          <g key={tick}>
            <line x1={rateChart.left} x2={width - rateChart.right} y1={y} y2={y} />
            <text x={rateChart.left - 9} y={y + 4} textAnchor="end">{formatPercent(tick)}</text>
          </g>
        )
      })}
      <line
        className="stats-chart__baseline"
        x1={rateChart.left}
        x2={width - rateChart.right}
        y1={height - rateChart.bottom}
        y2={height - rateChart.bottom}
      />
    </g>
  )
}

export function VerticalRateChart({
  label,
  rows,
  color = 'mint',
  categoryLabel,
}: {
  label: string
  rows: RateChartDatum[]
  color?: RateChartSeries['color']
  categoryLabel?: string
}) {
  const { containerRef, width, scrollable } = useChartWidth(320)
  const height = rateChart.height
  const plotHeight = height - rateChart.top - rateChart.bottom
  const plotWidth = width - rateChart.left - rateChart.right
  const band = rows.length ? plotWidth / rows.length : plotWidth
  const barWidth = Math.min(46, band * 0.58)
  const colorValue = chartColors[color]
  const baseline = height - rateChart.bottom
  const maxLabelChars = Math.max(7, Math.floor((band - 8) / 5.6))

  return (
    <div ref={containerRef} className={chartClassName(scrollable)}>
      <svg className="stats-chart__svg" style={{ width }} viewBox={`0 0 ${width} ${height}`} role="img" aria-label={label}>
        <ChartAxis width={width} height={height} plotHeight={plotHeight} />
        {rows.map((row, index) => {
          const center = rateChart.left + band * index + band / 2
          const barHeight = Math.max(0, (row.value ?? 0) * plotHeight)
          const xLabelEvery = rows.length > 12 ? 3 : rows.length > 8 ? 2 : 1
          const showLabel = index % xLabelEvery === 0 || index === rows.length - 1
          const labelLines = wrapAxisLabel(row.label, maxLabelChars)
          return (
            <g key={row.label}>
              {row.value !== null ? (
                <>
                  <rect
                    className="stats-chart__bar"
                    x={center - barWidth / 2}
                    y={baseline - barHeight}
                    width={barWidth}
                    height={Math.max(barHeight, 1)}
                    fill={colorValue}
                  >
                    <title>{`${row.label}: ${formatPercent(row.value)}, ${gameCount(row.games)}`}</title>
                  </rect>
                  {rows.length <= 12 ? (
                    <text className="stats-chart__value" x={center} y={baseline - barHeight - 8} textAnchor="middle">
                      {formatPercent(row.value)}
                    </text>
                  ) : null}
                </>
              ) : (
                <circle cx={center} cy={baseline} r="3" fill={chartColors.muted}>
                  <title>{`${row.label}: —, ${gameCount(row.games)}`}</title>
                </circle>
              )}
              {showLabel ? (
                <text className="stats-chart__label" x={center} y={baseline + 22} textAnchor="middle">
                  {labelLines.map((line, lineIndex) => (
                    <tspan key={line} x={center} dy={lineIndex === 0 ? 0 : 13}>{line}</tspan>
                  ))}
                </text>
              ) : null}
            </g>
          )
        })}
      </svg>
      <ChartDataTable label={label} rows={rows} categoryLabel={categoryLabel} />
    </div>
  )
}

export function LineRateChart({
  label,
  rows,
  color = 'mint',
  categoryLabel,
}: {
  label: string
  rows: RateChartDatum[]
  color?: RateChartSeries['color']
  categoryLabel?: string
}) {
  const { containerRef, width, scrollable } = useChartWidth(320)
  const height = rateChart.height
  const plotHeight = height - rateChart.top - rateChart.bottom
  const plotWidth = width - rateChart.left - rateChart.right
  const step = rows.length > 1 ? plotWidth / (rows.length - 1) : 0
  const baseline = height - rateChart.bottom
  const points = rows.map((row, index) => ({
    row,
    x: rateChart.left + step * index,
    y: row.value === null ? null : rateChart.top + (1 - row.value) * plotHeight,
  }))
  const path = linePath(points)
  const longestLabel = rows.reduce((max, row) => Math.max(max, row.label.length), 0)
  const labelGap = Math.max(38, longestLabel * 6.4 + 12)
  const labelEvery = (() => {
    if (rows.length <= 1) return 1
    if (rows.length > 12) {
      const maxLabels = Math.min(9, Math.max(2, Math.floor(plotWidth / labelGap)))
      return Math.max(1, Math.ceil((rows.length - 1) / (maxLabels - 1)))
    }
    return Math.max(1, Math.ceil(labelGap / Math.max(step, 1)))
  })()
  const lastTick = rows.length - 1
  const lastShownTick = Math.floor(lastTick / labelEvery) * labelEvery
  const showLastTick = lastTick > 0 && lastTick !== lastShownTick && (lastTick - lastShownTick) * step >= labelGap

  return (
    <div ref={containerRef} className={chartClassName(scrollable)}>
      <svg className="stats-chart__svg" style={{ width }} viewBox={`0 0 ${width} ${height}`} role="img" aria-label={label}>
        <ChartAxis width={width} height={height} plotHeight={plotHeight} />
        <path className={`stats-chart__line stats-chart__line--${color}`} d={path} />
        {points.map(({ row, x, y }, index) => (
          <g key={row.label}>
            {y !== null && row.value !== null ? (
              <circle className={`stats-chart__point stats-chart__point--${color}`} cx={x} cy={y} r="4.5">
                <title>{`${row.label}: ${formatPercent(row.value)}, ${gameCount(row.games)}`}</title>
              </circle>
            ) : (
              <circle className="stats-chart__point--missing" cx={x} cy={baseline} r="3">
                <title>{`${row.label}: —, ${gameCount(row.games)}`}</title>
              </circle>
            )}
            {index % labelEvery === 0 || (index === lastTick && showLastTick) ? (
              <text className="stats-chart__label" x={x} y={baseline + 22} textAnchor="middle">{row.label}</text>
            ) : null}
            {rows.length <= 8 && y !== null && row.value !== null ? (
              <text className="stats-chart__value" x={x} y={y - 11} textAnchor="middle">{formatPercent(row.value)}</text>
            ) : null}
          </g>
        ))}
      </svg>
      <ChartDataTable label={label} rows={rows} categoryLabel={categoryLabel} />
    </div>
  )
}

export function GroupedRateChart({
  label,
  categories,
  series,
  categoryLabel,
}: {
  label: string
  categories: string[]
  series: RateChartSeries[]
  categoryLabel?: string
}) {
  const { containerRef, width, scrollable } = useChartWidth(320)
  const height = rateChart.height
  const plotHeight = height - rateChart.top - rateChart.bottom
  const plotWidth = width - rateChart.left - rateChart.right
  const band = categories.length ? plotWidth / categories.length : plotWidth
  const groupWidth = Math.min(72, band * 0.72)
  const barWidth = Math.min(18, groupWidth / Math.max(series.length, 1) - 3)
  const baseline = height - rateChart.bottom
  const maxLabelChars = Math.max(7, Math.floor((band - 8) / 5.6))

  return (
    <div ref={containerRef} className={chartClassName(scrollable)}>
      <svg className="stats-chart__svg" style={{ width }} viewBox={`0 0 ${width} ${height}`} role="img" aria-label={label}>
        <ChartAxis width={width} height={height} plotHeight={plotHeight} />
        {categories.map((category, categoryIndex) => {
          const center = rateChart.left + band * categoryIndex + band / 2
          const labelLines = wrapAxisLabel(category, maxLabelChars)
          return (
            <g key={category}>
              {series.map((item, seriesIndex) => {
                const row = item.values[categoryIndex]
                const x = center - groupWidth / 2 + (seriesIndex + 0.5) * (groupWidth / series.length)
                const barHeight = Math.max(0, (row?.value ?? 0) * plotHeight)
                return row && row.value !== null ? (
                  <rect
                    key={item.key}
                    className="stats-chart__bar"
                    x={x - barWidth / 2}
                    y={baseline - barHeight}
                    width={barWidth}
                    height={Math.max(barHeight, 1)}
                    fill={chartColors[item.color]}
                  >
                    <title>{`${category}, ${item.label}: ${formatPercent(row.value)}, ${gameCount(row.games)}`}</title>
                  </rect>
                ) : null
              })}
              <text className="stats-chart__label" x={center} y={baseline + 22} textAnchor="middle">
                {labelLines.map((line, lineIndex) => (
                  <tspan key={line} x={center} dy={lineIndex === 0 ? 0 : 13}>{line}</tspan>
                ))}
              </text>
            </g>
          )
        })}
      </svg>
      <div className="stats-chart__legend" aria-hidden="true">
        {series.map((item) => <span key={item.key}><i className={`stats-chart__swatch stats-chart__swatch--${item.color}`} />{item.label}</span>)}
      </div>
      <ChartDataTable
        label={label}
        categoryLabel={categoryLabel}
        rows={categories.flatMap((category, index) => series.map((item) => ({
          label: `${category}: ${item.label}`,
          value: item.values[index]?.value ?? null,
          games: item.values[index]?.games ?? 0,
        })))}
      />
    </div>
  )
}

export function RequestMixChart({
  label,
  rows,
  segmentLabels,
}: {
  label: string
  rows: Array<{ label: string; accepted: number; rejected: number; unknown: number; acceptanceRate: number; winRate: number | null; games: number }>
  segmentLabels: [string, string, string]
}) {
  const { containerRef, width, scrollable } = useChartWidth(260)
  const compact = width < 560
  const labelColumn = compact ? 62 : 84
  const summaryColumn = 250
  const summaryGap = 14
  const rowHeight = compact ? 58 : 46
  const paddingTop = 6
  const height = paddingTop * 2 + rows.length * rowHeight
  const trackWidth = compact
    ? Math.max(80, width - labelColumn)
    : Math.max(120, width - labelColumn - summaryColumn - summaryGap)
  const summaryX = compact ? labelColumn : labelColumn + trackWidth + summaryGap
  const max = Math.max(...rows.map((row) => row.accepted + row.rejected + row.unknown), 1)

  return (
    <div ref={containerRef} className={`${chartClassName(scrollable, 'stats-chart--request')}${compact ? ' stats-chart--request-compact' : ''}`}>
      <svg className="stats-chart__svg" style={{ width }} viewBox={`0 0 ${width} ${height}`} role="img" aria-label={label}>
        {rows.map((row, index) => {
          const rowTop = paddingTop + index * rowHeight
          const center = compact ? rowTop + 16 : rowTop + rowHeight / 2
          const y = center - 8
          const total = row.accepted + row.rejected + row.unknown
          const acceptedWidth = (row.accepted / max) * trackWidth
          const rejectedWidth = (row.rejected / max) * trackWidth
          const unknownWidth = (row.unknown / max) * trackWidth
          return (
            <g key={`${row.label}-${index}`}>
              <text className="stats-chart__label" x="0" y={center + 4}>{row.label}</text>
              <rect className="stats-chart__track" x={labelColumn} y={y} width={trackWidth} height="16" />
              <rect x={labelColumn} y={y} width={Math.max(acceptedWidth, 0)} height="16" fill={chartColors.mint}>
                <title>{`${row.label}: ${row.accepted} ${t('common.accepted').toLocaleLowerCase()}`}</title>
              </rect>
              <rect x={labelColumn + acceptedWidth} y={y} width={Math.max(rejectedWidth, 0)} height="16" fill={chartColors.coral}>
                <title>{`${row.label}: ${row.rejected} ${t('common.rejected').toLocaleLowerCase()}`}</title>
              </rect>
              <rect x={labelColumn + acceptedWidth + rejectedWidth} y={y} width={Math.max(unknownWidth, 0)} height="16" fill={chartColors.muted}>
                <title>{`${row.label}: ${row.unknown} ${t('swaps.unknownOutcomes').toLocaleLowerCase()}`}</title>
              </rect>
              <text className="stats-chart__request-summary" x={summaryX} y={compact ? center + 24 : center - 2}>
                <tspan>{`${t('swaps.requestCount', { count: total })} · ${formatPercent(row.acceptanceRate)} ${t('swaps.acceptanceRate').toLocaleLowerCase()}`}</tspan>
                <tspan x={summaryX} dy="14">
                  {row.winRate === null ? '—' : `${formatPercent(row.winRate)} ${t('stats.winRate').toLocaleLowerCase()} · ${gameCount(row.games)}`}
                </tspan>
              </text>
            </g>
          )
        })}
      </svg>
      <div className="stats-chart__legend" aria-hidden="true">
        {segmentLabels.map((item, index) => {
          const color = (['mint', 'coral', 'muted'] as const)[index]
          return <span key={item}><i className={`stats-chart__swatch stats-chart__swatch--${color}`} />{item}</span>
        })}
      </div>
      <div className="visually-hidden">
        <table aria-label={label}>
          <thead><tr><th>{t('stats.position')}</th><th>{t('swaps.requests')}</th><th>{t('common.accepted')}</th><th>{t('common.rejected')}</th><th>{t('swaps.unknownOutcomes')}</th><th>{t('swaps.acceptanceRate')}</th><th>{t('stats.winRate')}</th><th>{t('stats.games')}</th></tr></thead>
          <tbody>{rows.map((row) => <tr key={row.label}><th>{row.label}</th><td>{row.accepted + row.rejected + row.unknown}</td><td>{row.accepted}</td><td>{row.rejected}</td><td>{row.unknown}</td><td>{formatPercent(row.acceptanceRate)}</td><td>{row.winRate === null ? '—' : formatPercent(row.winRate)}</td><td>{gameCount(row.games)}</td></tr>)}</tbody>
        </table>
      </div>
    </div>
  )
}

export function ConfidenceIntervalChart({
  label,
  rows,
  categoryLabel,
}: {
  label: string
  rows: IntervalChartDatum[]
  categoryLabel?: string
}) {
  const { containerRef, width, scrollable } = useChartWidth(260)
  const compact = width < 480
  const left = compact ? 72 : 132
  const right = compact ? 58 : 92
  const top = 12
  const rowHeight = compact ? 32 : 34
  const height = top + rows.length * rowHeight + 34
  const plotWidth = width - left - right
  const rowsBottom = top + rows.length * rowHeight
  return (
    <div ref={containerRef} className={chartClassName(scrollable, 'stats-chart--confidence')}>
      <svg className="stats-chart__svg" style={{ width }} viewBox={`0 0 ${width} ${height}`} role="img" aria-label={label}>
        {[0, 0.25, 0.5, 0.75, 1].map((tick) => {
          const x = left + tick * plotWidth
          return <g key={tick}><line className="stats-chart__interval-grid" x1={x} x2={x} y1={top} y2={rowsBottom} /><text className="stats-chart__axis-label" x={x} y={height - 10} textAnchor="middle">{formatPercent(tick)}</text></g>
        })}
        {rows.map((row, index) => {
          const y = top + index * rowHeight + rowHeight / 2
          const pointX = row.value === null ? null : left + row.value * plotWidth
          return (
            <g key={row.label}>
              <text className="stats-chart__label" x={left - 12} y={y + 4} textAnchor="end">{row.label}</text>
              <line className="stats-chart__interval" x1={left + row.low * plotWidth} x2={left + row.high * plotWidth} y1={y} y2={y} />
              <line className="stats-chart__interval-cap" x1={left + row.low * plotWidth} x2={left + row.low * plotWidth} y1={y - 5} y2={y + 5} />
              <line className="stats-chart__interval-cap" x1={left + row.high * plotWidth} x2={left + row.high * plotWidth} y1={y - 5} y2={y + 5} />
              {pointX !== null && row.value !== null ? (
                <circle className="stats-chart__interval-point" cx={pointX} cy={y} r="4.5"><title>{`${row.label}: ${formatPercent(row.value)}, ${t('stats.confidenceRange', { low: formatPercent(row.low), high: formatPercent(row.high) })}, ${gameCount(row.games)}`}</title></circle>
              ) : (
                <text className="stats-chart__interval-sample" x={left} y={y + 4} textAnchor="middle">—</text>
              )}
              <text className="stats-chart__interval-sample" x={width - 2} y={y + 4} textAnchor="end">{gameCount(row.games)}</text>
            </g>
          )
        })}
      </svg>
      <ChartDataTable label={label} rows={rows} categoryLabel={categoryLabel} />
    </div>
  )
}

export function CheckpointLineChart({
  label,
  points,
  formatValue,
  unitLabel,
}: {
  label: string
  points: Array<{ minute: number; accepted: number | null; acceptedSamples: number; rejected: number | null; rejectedSamples: number }>
  formatValue: (value: number) => string
  unitLabel: string
}) {
  const { containerRef, width, scrollable } = useChartWidth(220)
  const height = 210
  const left = 48
  const right = 22
  const top = 12
  const bottom = 32
  const plotWidth = width - left - right
  const plotHeight = height - top - bottom
  const values = points.flatMap((point) => [point.accepted, point.rejected]).filter((value): value is number => value !== null)
  if (values.length === 0) return <p className="stats-chart__empty">{t('stats.noCheckpointData')}</p>
  const bound = Math.max(...values.map(Math.abs), 1) * 1.12
  const yFor = (value: number) => top + ((bound - value) / (2 * bound)) * plotHeight
  const xFor = (index: number) => points.length > 1 ? left + (index / (points.length - 1)) * plotWidth : left + plotWidth / 2
  const series: Array<{ key: 'accepted' | 'rejected'; label: string; color: 'mint' | 'coral' }> = [
    { key: 'accepted', label: t('common.accepted'), color: 'mint' as const },
    { key: 'rejected', label: t('common.rejected'), color: 'coral' as const },
  ]
  return (
    <div ref={containerRef} className={chartClassName(scrollable)}>
      <svg className="stats-chart__svg" style={{ width }} viewBox={`0 0 ${width} ${height}`} role="img" aria-label={label}>
        {[bound, bound / 2, 0, -bound / 2, -bound].map((tick, index) => {
          const y = yFor(tick)
          return <g key={index}><line className={tick === 0 ? 'stats-chart__zero' : 'stats-chart__interval-grid'} x1={left} x2={width - right} y1={y} y2={y} /><text className="stats-chart__axis-label" x={left - 8} y={y + 4} textAnchor="end">{formatValue(tick)}</text></g>
        })}
        {series.map((item) => {
          const path = linePath(points.map((point, index) => {
            const value = point[item.key]
            return { x: xFor(index), y: value === null ? null : yFor(value) }
          }))
          return <path key={item.key} className={`stats-chart__line stats-chart__line--${item.color}`} d={path} />
        })}
        {points.map((point, index) => (
          <g key={point.minute}>
            <text className="stats-chart__label" x={xFor(index)} y={height - 10} textAnchor="middle">{t('review.minuteMark', { minute: point.minute })}</text>
            {series.map((item) => {
              const value = point[item.key]
              const samples = point[`${item.key}Samples` as 'acceptedSamples' | 'rejectedSamples']
              if (value === null) return null
              return <circle key={item.key} className={`stats-chart__point stats-chart__point--${item.color}`} cx={xFor(index)} cy={yFor(value)} r="4.5"><title>{`${item.label}, ${t('review.minuteMark', { minute: point.minute })}: ${formatValue(value)} ${unitLabel}, ${t('stats.impactSamples', { count: samples })}`}</title></circle>
            })}
          </g>
        ))}
      </svg>
      <div className="stats-chart__legend" aria-hidden="true">
        {series.map((item) => <span key={item.key}><i className={`stats-chart__swatch stats-chart__swatch--${item.color}`} />{item.label}</span>)}
      </div>
      <div className="visually-hidden">
        <table aria-label={label}>
          <thead>
            <tr>
              <th scope="col">{t('stats.chartCheckpoint')}</th>
              <th scope="col">{t('common.accepted')}</th>
              <th scope="col">{t('stats.games')}</th>
              <th scope="col">{t('common.rejected')}</th>
              <th scope="col">{t('stats.games')}</th>
            </tr>
          </thead>
          <tbody>
            {points.map((point) => (
              <tr key={point.minute}>
                <th scope="row">{t('review.minuteMark', { minute: point.minute })}</th>
                <td>{point.accepted === null ? '—' : formatValue(point.accepted)}</td>
                <td>{t('stats.impactSamples', { count: point.acceptedSamples })}</td>
                <td>{point.rejected === null ? '—' : formatValue(point.rejected)}</td>
                <td>{t('stats.impactSamples', { count: point.rejectedSamples })}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
