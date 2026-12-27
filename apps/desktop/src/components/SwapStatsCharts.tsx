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
  { metric: 'plates_destroyed', labelKey: 'review.metricPlates' },
  { metric: 'outer_towers_destroyed', labelKey: 'review.metricOuterTowers' },
]

const CHECKPOINT_METRICS: ReadonlyArray<{
  metric: 'gold' | 'cs' | 'xp'
  labelKey: TranslationKey
}> = [
  { metric: 'gold', labelKey: 'review.metricGold' },
  { metric: 'cs', labelKey: 'review.metricCs' },
  { metric: 'xp', labelKey: 'review.metricXp' },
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

function pairedDeltaAt(
  partnerPoints: TimelineMetricPoint[],
  targetPoints: TimelineMetricPoint[],
  targetSeconds: number,
): number | null {
  let closest: { distance: number; delta: number } | null = null
  for (const partnerPoint of partnerPoints) {
    if (partnerPoint.value === null) continue
    const targetPoint = targetPoints.find(
      (point) => point.time_seconds === partnerPoint.time_seconds,
    )
    if (!targetPoint || targetPoint.value === null) continue
    const distance = Math.abs(partnerPoint.time_seconds - targetSeconds)
    if (!closest || distance < closest.distance) {
      closest = { distance, delta: partnerPoint.value - targetPoint.value }
    }
  }
  return closest && closest.distance <= 90 ? closest.delta : null
}

function LaneCheckpoint({
  minute,
  partner,
  target,
}: {
  minute: number
  partner: NonNullable<MatchTimelineAnalysis['swap_partner']>
  target: NonNullable<MatchTimelineAnalysis['comparison_target']>
}) {
  return (
    <article className="review-lane-checkpoint">
      <h5>{t('review.minuteMark', { minute })}</h5>
      <dl>
        {CHECKPOINT_METRICS.map(({ metric, labelKey }) => {
          const delta = pairedDeltaAt(
            partner.metrics[metric],
            target.metrics[metric],
            minute * 60,
          )
          const tone = delta === null ? 'missing' : delta > 0 ? 'positive' : delta < 0 ? 'negative' : 'neutral'
          return (
            <div key={metric}>
              <dt>{t(labelKey)}</dt>
              <dd className={`review-lane-checkpoint__delta review-lane-checkpoint__delta--${tone}`}>
                {delta === null ? '—' : `${delta > 0 ? '+' : ''}${formatValue(delta)}`}
              </dd>
            </div>
          )
        })}
      </dl>
    </article>
  )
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
  partnerPoints,
  targetPoints,
  duration,
}: {
  title: string
  partnerPoints: TimelineMetricPoint[]
  targetPoints: TimelineMetricPoint[]
  duration: number
}) {
  const allPoints = [...partnerPoints, ...targetPoints]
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
    partner: t('review.timelineLegendPartner'),
    target: t('review.timelineLegendTarget'),
  })

  return (
    <figure className="timeline-chart" data-metric={title}>
      <figcaption>
        <span className="timeline-chart__title">{title}</span>
        <span className="timeline-chart__legend">
          <span className="timeline-chart__legend-item timeline-chart__legend-item--partner">
            {t('review.timelineLegendPartner')}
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
              { tone: 'partner', points: partnerPoints },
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
  const subtitleKey =
    timeline?.swap_accepted === false
      ? 'review.rejectedSwapTimelineSubtitle'
      : 'review.swapTimelineSubtitle'
  const heading = (
    <div className="review-section__heading">
      <div>
        <h3 id="swap-stats-title">{t('review.swapTimelineTitle')}</h3>
        <p>{t(subtitleKey)}</p>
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

  const partner = timeline.swap_partner
  const target = timeline.comparison_target

  return (
    <section className="review-section review-timeline" aria-labelledby="swap-stats-title">
      {heading}

      {timeline.notice ? (
        <p className="review-panel__notice" role="status">
          {t(TIMELINE_NOTICE_KEYS[timeline.notice])}
        </p>
      ) : null}

      {partner && target ? (
        <>
          <dl className="review-timeline__context">
            <div>
              <dt>{t(timeline.swap_accepted === false ? 'review.requestedSwapPartner' : 'review.swapPartner')}</dt>
              <dd>
                <ChampionLabel id={partner.champion_id} />
                <span>{formatPosition(partner.team_position)}</span>
              </dd>
            </div>
            <div>
              <dt>{t('review.swapRequestOutcome')}</dt>
              <dd>{t(timeline.swap_accepted === false ? 'review.swapRejected' : 'review.swapAccepted')}</dd>
            </div>
            <div>
              <dt>{t('review.comparedEnemy')}</dt>
              <dd>
                <ChampionLabel id={target.champion_id} />
                <span>{formatPosition(target.team_position)}</span>
              </dd>
            </div>
          </dl>

          <section className="review-lane-checkpoints" aria-label={t('review.laneCheckpointsTitle')}>
            <h4>{t('review.laneCheckpointsTitle')}</h4>
            <div className="review-lane-checkpoints__grid">
              {[10, 15, 20].map((minute) => (
                <LaneCheckpoint key={minute} minute={minute} partner={partner} target={target} />
              ))}
            </div>
          </section>

          <div className="review-timeline__grid">
            {CHART_METRICS.map(({ metric, labelKey }) => (
              <TimeSeriesChart
                key={metric}
                title={t(labelKey)}
                partnerPoints={partner.metrics[metric]}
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
