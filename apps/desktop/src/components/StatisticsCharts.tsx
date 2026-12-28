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

const chartBox = { width: 760, left: 46, right: 18, top: 18, bottom: 58 }
const gameCount = (count: number) => `${count} ${t(count === 1 ? 'common.game' : 'common.games')}`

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

function ChartDataTable({ label, rows, categoryLabel }: { label: string; rows: RateChartDatum[]; categoryLabel?: string }) {
  return (
    <table className="visually-hidden" aria-label={label}>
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
  )
}

function ChartAxis({ height, plotHeight }: { height: number; plotHeight: number }) {
  const ticks = [0, 0.25, 0.5, 0.75, 1]
  return (
    <g className="stats-chart__axis" aria-hidden="true">
      {ticks.map((tick) => {
        const y = chartBox.top + (1 - tick) * plotHeight
        return (
          <g key={tick}>
            <line x1={chartBox.left} x2={chartBox.width - chartBox.right} y1={y} y2={y} />
            <text x={chartBox.left - 9} y={y + 4} textAnchor="end">{formatPercent(tick)}</text>
          </g>
        )
      })}
      <line
        className="stats-chart__baseline"
        x1={chartBox.left}
        x2={chartBox.width - chartBox.right}
        y1={height - chartBox.bottom}
        y2={height - chartBox.bottom}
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
  const height = rows.length > 12 ? 300 : 284
  const plotHeight = height - chartBox.top - chartBox.bottom
  const plotWidth = chartBox.width - chartBox.left - chartBox.right
  const band = rows.length ? plotWidth / rows.length : plotWidth
  const barWidth = Math.min(42, band * 0.62)
  const colorValue = chartColors[color]

  return (
    <div className="stats-chart">
      <svg className="stats-chart__svg" viewBox={`0 0 ${chartBox.width} ${height}`} role="img" aria-label={label}>
        <ChartAxis height={height} plotHeight={plotHeight} />
        {rows.map((row, index) => {
          const center = chartBox.left + band * index + band / 2
          const barHeight = Math.max(0, (row.value ?? 0) * plotHeight)
          const xLabelEvery = rows.length > 12 ? 3 : rows.length > 8 ? 2 : 1
          const showLabel = index % xLabelEvery === 0 || index === rows.length - 1
          return (
            <g key={row.label}>
              {row.value !== null ? (
                <>
                  <rect
                    className="stats-chart__bar"
                    x={center - barWidth / 2}
                    y={height - chartBox.bottom - barHeight}
                    width={barWidth}
                    height={Math.max(barHeight, 1)}
                    fill={colorValue}
                  >
                    <title>{`${row.label}: ${formatPercent(row.value)}, ${gameCount(row.games)}`}</title>
                  </rect>
                  {rows.length <= 12 ? (
                    <text className="stats-chart__value" x={center} y={height - chartBox.bottom - barHeight - 8} textAnchor="middle">
                      {formatPercent(row.value)}
                    </text>
                  ) : null}
                </>
              ) : (
                <circle cx={center} cy={height - chartBox.bottom} r="3" fill={chartColors.muted}>
                  <title>{`${row.label}: —, ${gameCount(row.games)}`}</title>
                </circle>
              )}
              {showLabel ? (
                <text className="stats-chart__label" x={center} y={height - chartBox.bottom + 20} textAnchor="middle">
                  {row.label}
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
  const height = 284
  const plotHeight = height - chartBox.top - chartBox.bottom
  const plotWidth = chartBox.width - chartBox.left - chartBox.right
  const step = rows.length > 1 ? plotWidth / (rows.length - 1) : 0
  const points = rows.map((row, index) => ({
    row,
    x: chartBox.left + step * index,
    y: row.value === null ? null : chartBox.top + (1 - row.value) * plotHeight,
  }))
  const path = linePath(points)

  return (
    <div className="stats-chart">
      <svg className="stats-chart__svg" viewBox={`0 0 ${chartBox.width} ${height}`} role="img" aria-label={label}>
        <ChartAxis height={height} plotHeight={plotHeight} />
        <path className={`stats-chart__line stats-chart__line--${color}`} d={path} />
        {points.map(({ row, x, y }, index) => (
          <g key={row.label}>
            {y !== null && row.value !== null ? (
              <circle className={`stats-chart__point stats-chart__point--${color}`} cx={x} cy={y} r="4.5">
                  <title>{`${row.label}: ${formatPercent(row.value)}, ${gameCount(row.games)}`}</title>
              </circle>
            ) : (
              <circle className="stats-chart__point--missing" cx={x} cy={height - chartBox.bottom} r="3">
                <title>{`${row.label}: —, ${gameCount(row.games)}`}</title>
              </circle>
            )}
            {(rows.length <= 12 || index % 3 === 0 || index === rows.length - 1) ? (
              <text className="stats-chart__label" x={x} y={height - chartBox.bottom + 20} textAnchor="middle">{row.label}</text>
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
  const height = Math.max(284, 230 + categories.length * 27)
  const plotHeight = height - chartBox.top - chartBox.bottom
  const plotWidth = chartBox.width - chartBox.left - chartBox.right
  const band = categories.length ? plotWidth / categories.length : plotWidth
  const groupWidth = Math.min(62, band * 0.72)
  const barWidth = Math.min(17, groupWidth / Math.max(series.length, 1) - 3)
  return (
    <div className="stats-chart">
      <svg className="stats-chart__svg" viewBox={`0 0 ${chartBox.width} ${height}`} role="img" aria-label={label}>
        <ChartAxis height={height} plotHeight={plotHeight} />
        {categories.map((category, categoryIndex) => {
          const center = chartBox.left + band * categoryIndex + band / 2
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
                    y={height - chartBox.bottom - barHeight}
                    width={barWidth}
                    height={Math.max(barHeight, 1)}
                    fill={chartColors[item.color]}
                  >
                    <title>{`${category}, ${item.label}: ${formatPercent(row.value)}, ${gameCount(row.games)}`}</title>
                  </rect>
                ) : null
              })}
              <text className="stats-chart__label" x={center} y={height - chartBox.bottom + 20} textAnchor="middle">{category}</text>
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
  const width = 760
  const labelWidth = 84
  const trackWidth = 360
  const rowHeight = 55
  const height = 56 + rows.length * rowHeight
  const max = Math.max(...rows.map((row) => row.accepted + row.rejected + row.unknown), 1)
  return (
    <div className="stats-chart stats-chart--scrollable">
      <svg className="stats-chart__svg stats-chart__svg--request" viewBox={`0 0 ${width} ${height}`} role="img" aria-label={label}>
        {rows.map((row, index) => {
          const y = 35 + index * rowHeight
          const total = row.accepted + row.rejected + row.unknown
          const acceptedWidth = (row.accepted / max) * trackWidth
          const rejectedWidth = (row.rejected / max) * trackWidth
          const unknownWidth = (row.unknown / max) * trackWidth
          return (
            <g key={`${row.label}-${index}`}>
              <text className="stats-chart__label" x="0" y={y + 16}>{row.label}</text>
              <rect x={labelWidth} y={y} width={Math.max(acceptedWidth, 0)} height="19" fill={chartColors.mint}>
                <title>{`${row.label}: ${row.accepted} ${t('common.accepted').toLocaleLowerCase()}`}</title>
              </rect>
              <rect x={labelWidth + acceptedWidth} y={y} width={Math.max(rejectedWidth, 0)} height="19" fill={chartColors.coral}>
                <title>{`${row.label}: ${row.rejected} ${t('common.rejected').toLocaleLowerCase()}`}</title>
              </rect>
              <rect x={labelWidth + acceptedWidth + rejectedWidth} y={y} width={Math.max(unknownWidth, 0)} height="19" fill={chartColors.muted}>
                <title>{`${row.label}: ${row.unknown} ${t('swaps.unknownOutcomes').toLocaleLowerCase()}`}</title>
              </rect>
              <text className="stats-chart__request-summary" x={labelWidth + trackWidth + 14} y={y + 10}>
                <tspan>{`${t('swaps.requestCount', { count: total })}  ·  ${formatPercent(row.acceptanceRate)} ${t('swaps.acceptanceRate').toLocaleLowerCase()}`}</tspan>
                <tspan x={labelWidth + trackWidth + 14} dy="18">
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
      <table className="visually-hidden" aria-label={label}>
        <thead><tr><th>{t('stats.position')}</th><th>{t('swaps.requests')}</th><th>{t('common.accepted')}</th><th>{t('common.rejected')}</th><th>{t('swaps.unknownOutcomes')}</th><th>{t('swaps.acceptanceRate')}</th><th>{t('stats.winRate')}</th><th>{t('stats.games')}</th></tr></thead>
        <tbody>{rows.map((row) => <tr key={row.label}><th>{row.label}</th><td>{row.accepted + row.rejected + row.unknown}</td><td>{row.accepted}</td><td>{row.rejected}</td><td>{row.unknown}</td><td>{formatPercent(row.acceptanceRate)}</td><td>{row.winRate === null ? '—' : formatPercent(row.winRate)}</td><td>{gameCount(row.games)}</td></tr>)}</tbody>
      </table>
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
  const width = 760
  const left = 180
  const right = 32
  const top = 25
  const rowHeight = 34
  const height = top + rows.length * rowHeight + 35
  const plotWidth = width - left - right
  return (
    <div className="stats-chart stats-chart--scrollable">
      <svg className="stats-chart__svg" viewBox={`0 0 ${width} ${height}`} role="img" aria-label={label}>
        {[0, 0.25, 0.5, 0.75, 1].map((tick) => {
          const x = left + tick * plotWidth
          return <g key={tick}><line className="stats-chart__interval-grid" x1={x} x2={x} y1={top - 10} y2={height - 31} /><text className="stats-chart__axis-label" x={x} y={height - 10} textAnchor="middle">{formatPercent(tick)}</text></g>
        })}
        {rows.map((row, index) => {
          const y = top + index * rowHeight
          const pointX = row.value === null ? null : left + row.value * plotWidth
          return (
            <g key={row.label}>
              <text className="stats-chart__label" x={left - 12} y={y + 5} textAnchor="end">{row.label}</text>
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
  const width = 760
  const height = 250
  const left = 50
  const right = 20
  const top = 20
  const bottom = 38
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
    <div className="stats-chart">
      <svg className="stats-chart__svg" viewBox={`0 0 ${width} ${height}`} role="img" aria-label={label}>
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
              return <circle key={item.key} className={`stats-chart__point stats-chart__point--${item.color}`} cx={xFor(index)} cy={yFor(value)} r="5"><title>{`${item.label}, ${t('review.minuteMark', { minute: point.minute })}: ${formatValue(value)} ${unitLabel}, ${t('stats.impactSamples', { count: samples })}`}</title></circle>
            })}
          </g>
        ))}
      </svg>
      <div className="stats-chart__legend" aria-hidden="true">
        {series.map((item) => <span key={item.key}><i className={`stats-chart__swatch stats-chart__swatch--${item.color}`} />{item.label}</span>)}
      </div>
      <table className="visually-hidden" aria-label={label}>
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
  )
}
