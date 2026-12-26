import ChampionLabel from './ChampionLabel'
import { numberLocale, t, type TranslationKey } from '../i18n'
import { formatPosition } from '../utils/format'
import type {
  MatchTimelineAnalysis,
  TimelineMetric,
  TimelineMetricPoint,
  TimelineNotice,
} from '../types/core'

type SwapStatsChartsProps = {
  timeline: MatchTimelineAnalysis | null
}

const CHART_METRICS: ReadonlyArray<{ metric: TimelineMetric; labelKey: TranslationKey }> = [
  { metric: 'kills', labelKey: 'review.metricKills' },
  { metric: 'deaths', labelKey: 'review.metricDeaths' },
  { metric: 'assists', labelKey: 'review.metricAssists' },
  { metric: 'cs', labelKey: 'review.metricCs' },
  { metric: 'gold', labelKey: 'review.metricGold' },
  { metric: 'current_gold', labelKey: 'review.metricCurrentGold' },
  { metric: 'xp', labelKey: 'review.metricXp' },
  { metric: 'level', labelKey: 'review.metricLevel' },
  { metric: 'wards_placed', labelKey: 'review.metricWards' },
]

const TIMELINE_NOTICE_KEYS: Record<TimelineNotice, TranslationKey> = {
  no_accepted_swap: 'review.timelineNoAcceptedSwap',
  swap_partner_unresolved: 'review.timelinePartnerUnresolved',
  opponent_not_found: 'review.timelineOpponentMissing',
  participant_mapping_unresolved: 'review.timelineMappingUnresolved',
}

const CHART_WIDTH = 420
const CHART_HEIGHT = 190
const PADDING = { top: 16, right: 14, bottom: 28, left: 48 }
const PLOT_WIDTH = CHART_WIDTH - PADDING.left - PADDING.right
const PLOT_HEIGHT = CHART_HEIGHT - PADDING.top - PADDING.bottom

function formatTime(seconds: number): string {
  const safe = Math.max(0, Math.round(seconds))
  const minutes = Math.floor(safe / 60)
  const remainder = safe % 60
  return `${minutes}:${String(remainder).padStart(2, '0')}`
}

function formatAxisValue(value: number): string {
  if (value >= 1000) {
    const thousands = value / 1000
    return `${Number.isInteger(thousands) ? thousands : thousands.toFixed(1)}k`
  }
  if (value < 10 && !Number.isInteger(value)) return value.toFixed(1)
  return String(Math.round(value))
}

function formatValue(value: number): string {
  return Math.round(value).toLocaleString(numberLocale())
}

function pathSegments(
  points: TimelineMetricPoint[],
  xScale: (time: number) => number,
  yScale: (value: number) => number,
): string[] {
  const segments: string[] = []
  let current = ''
  for (const point of points) {
    if (point.value === null) {
      if (current) segments.push(current)
      current = ''
      continue
    }
    const command = current ? 'L' : 'M'
    const part = `${command} ${xScale(point.time_seconds).toFixed(1)} ${yScale(point.value).toFixed(1)}`
    current = current ? `${current} ${part}` : part
  }
  if (current) segments.push(current)
  return segments
}

function TimeSeriesChart({
  title,
  userPoints,
  targetPoints,
  duration,
}: {
  title: string
  userPoints: TimelineMetricPoint[]
  targetPoints: TimelineMetricPoint[]
  duration: number
}) {
  const allPoints = [...userPoints, ...targetPoints]
  const values = allPoints.flatMap((point) => (point.value === null ? [] : [point.value]))
  const hasData = values.length > 0
  const maxTime = Math.max(
    duration,
    ...allPoints.map((point) => point.time_seconds),
    1,
  )
  const maxValue = Math.max(1, ...values)
  const xScale = (time: number) => PADDING.left + (Math.max(0, time) / maxTime) * PLOT_WIDTH
  const yScale = (value: number) =>
    PADDING.top + PLOT_HEIGHT - (Math.max(0, value) / maxValue) * PLOT_HEIGHT
  const yTicks = [0, maxValue / 2, maxValue]
  const xTicks = [0, maxTime / 2, maxTime]
  const ariaLabel = t('review.chartAria', {
    metric: title,
    user: t('review.timelineLegendUser'),
    target: t('review.timelineLegendTarget'),
  })

  return (
    <figure className="timeline-chart" data-metric={title}>
      <figcaption>
        <span className="timeline-chart__title">{title}</span>
        <span className="timeline-chart__legend">
          <span className="timeline-chart__legend-item timeline-chart__legend-item--user">
            {t('review.timelineLegendUser')}
          </span>
          <span className="timeline-chart__legend-item timeline-chart__legend-item--target">
            {t('review.timelineLegendTarget')}
          </span>
        </span>
      </figcaption>

      {hasData ? (
        <svg
          className="timeline-chart__svg"
          viewBox={`0 0 ${CHART_WIDTH} ${CHART_HEIGHT}`}
          role="img"
          aria-label={ariaLabel}
        >
          <title>{title}</title>
          <desc>{ariaLabel}</desc>

          {yTicks.map((tick) => {
            const y = yScale(tick)
            return (
              <g key={`y-${tick}`}>
                <line
                  className="timeline-chart__grid"
                  x1={PADDING.left}
                  x2={PADDING.left + PLOT_WIDTH}
                  y1={y}
                  y2={y}
                />
                <text
                  className="timeline-chart__axis-label"
                  x={PADDING.left - 8}
                  y={y + 3}
                  textAnchor="end"
                >
                  {formatAxisValue(tick)}
                </text>
              </g>
            )
          })}

          {xTicks.map((tick, index) => {
            const x = xScale(tick)
            return (
              <text
                key={`x-${tick}-${index}`}
                className="timeline-chart__axis-label"
                x={x}
                y={CHART_HEIGHT - 8}
                textAnchor={index === 0 ? 'start' : index === xTicks.length - 1 ? 'end' : 'middle'}
              >
                {formatTime(tick)}
              </text>
            )
          })}

          {(
            [
              { tone: 'user', points: userPoints },
              { tone: 'target', points: targetPoints },
            ] as const
          ).map(({ tone, points }) => (
            <g key={tone} className={`timeline-chart__series timeline-chart__series--${tone}`}>
              {pathSegments(points, xScale, yScale).map((path, index) => (
                <path key={`path-${index}`} d={path} />
              ))}
              {points.map((point, index) =>
                point.value === null ? null : (
                  <circle
                    key={`point-${index}`}
                    cx={xScale(point.time_seconds)}
                    cy={yScale(point.value)}
                    r={2}
                  >
                    <title>{`${formatTime(point.time_seconds)} · ${formatValue(point.value)}`}</title>
                  </circle>
                ),
              )}
            </g>
          ))}
        </svg>
      ) : (
        <p className="timeline-chart__empty">{t('review.chartEmpty')}</p>
      )}
    </figure>
  )
}

export default function SwapStatsCharts({ timeline }: SwapStatsChartsProps) {
  const heading = (
    <div className="review-section__heading">
      <div>
        <h3 id="swap-stats-title">{t('review.swapTimelineTitle')}</h3>
        <p>{t('review.swapTimelineSubtitle')}</p>
      </div>
    </div>
  )

  if (!timeline) {
    return (
      <section className="review-section review-timeline" aria-labelledby="swap-stats-title">
        {heading}
        <p className="review-panel__notice">{t('review.timelineUnavailable')}</p>
      </section>
    )
  }

  const user = timeline.user
  const target = timeline.comparison_target

  return (
    <section className="review-section review-timeline" aria-labelledby="swap-stats-title">
      {heading}

      {timeline.notice ? (
        <p className="review-panel__notice" role="status">
          {t(TIMELINE_NOTICE_KEYS[timeline.notice])}
        </p>
      ) : null}

      {user && target ? (
        <>
          <dl className="review-timeline__context">
            <div>
              <dt>{t('review.yourSeries')}</dt>
              <dd>
                <ChampionLabel id={user.champion_id} />
                <span>{formatPosition(user.team_position)}</span>
              </dd>
            </div>
            <div>
              <dt>{t('review.swapPartner')}</dt>
              <dd>
                <ChampionLabel id={timeline.swap_partner_champion_id} />
                <span>{formatPosition(timeline.swap_partner_position)}</span>
              </dd>
            </div>
            <div>
              <dt>{t('review.comparedEnemy')}</dt>
              <dd>
                <ChampionLabel id={target.champion_id} />
                <span>{formatPosition(target.team_position)}</span>
              </dd>
            </div>
          </dl>

          <div className="review-timeline__grid">
            {CHART_METRICS.map(({ metric, labelKey }) => (
              <TimeSeriesChart
                key={metric}
                title={t(labelKey)}
                userPoints={user.metrics[metric]}
                targetPoints={target.metrics[metric]}
                duration={timeline.duration_seconds}
              />
            ))}
          </div>
        </>
      ) : null}

      {timeline.unavailable_metrics.length > 0 ? (
        <p className="review-timeline__note">{t('review.timelineUnavailableMetrics')}</p>
      ) : null}
    </section>
  )
}
