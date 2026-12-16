import { FormField, Select, type SelectOption } from '../../shared/design-system'
import { formatCalendarDate } from '../../shared/format'
import { timelineBar, timelineYears } from './season-timeline'
import type { Season } from './seasons-api'
import styles from './SeasonTimeline.module.css'

const MONTH_LABELS = Array.from({ length: 12 }, (_, month) =>
  new Intl.DateTimeFormat('es-MX', { month: 'short', timeZone: 'UTC' })
    .format(new Date(Date.UTC(2026, month, 1)))
    .replace('.', ''),
)

export interface SeasonTimelineProps {
  /** Every season of the hotel; only the active ones are drawn (the others do not apply). */
  seasons: readonly Season[]
  year: number
  onYearChange: (year: number) => void
  currentYear: number
}

/**
 * The year at a glance: one bar per active season over twelve months, so the overlaps are visible.
 * Each bar sits under a text line with the name, the dates, the priority and, when it crosses
 * another season, who: the list of lines is the accessible version of the drawing (the bars are
 * decoration for the eyes).
 */
export function SeasonTimeline({ seasons, year, onYearChange, currentYear }: SeasonTimelineProps) {
  const years: SelectOption[] = timelineYears(seasons, currentYear).map((value) => ({
    value: String(value),
    label: String(value),
  }))
  const drawn = seasons
    .filter((season) => season.is_active)
    .flatMap((season) => {
      const bar = timelineBar(season, year)
      return bar ? [{ season, bar }] : []
    })

  return (
    <section className={styles.timeline} aria-labelledby="season-timeline-title">
      <div className={styles.heading}>
        <h2 id="season-timeline-title" className={styles.title}>
          Línea de tiempo del año
        </h2>
        <div className={styles.yearSelect}>
          <FormField label="Año">
            <Select
              options={years}
              value={String(year)}
              onChange={(event) => {
                onYearChange(Number(event.target.value))
              }}
            />
          </FormField>
        </div>
      </div>
      {drawn.length === 0 ? (
        <p className={styles.empty}>No hay temporadas activas en {year}.</p>
      ) : (
        <>
          <ol className={styles.months} aria-hidden="true">
            {MONTH_LABELS.map((month) => (
              <li key={month}>{month}</li>
            ))}
          </ol>
          <ul className={styles.list} aria-label={`Temporadas activas de ${year}`}>
            {drawn.map(({ season, bar }) => (
              <li key={season.id}>
                <div className={styles.label}>
                  <span className={styles.name}>{season.name}</span>
                  <span className={styles.meta}>
                    {formatCalendarDate(season.start_date)} – {formatCalendarDate(season.end_date)}
                  </span>
                  <span className={styles.meta}>Prioridad {season.priority}</span>
                  {season.overlapping_seasons.length > 0 && (
                    <span className={styles.overlapNote}>
                      Se traslapa con{' '}
                      {season.overlapping_seasons.map((other) => other.name).join(', ')}
                    </span>
                  )}
                </div>
                <div className={styles.track} aria-hidden="true">
                  <div
                    className={`${styles.bar} ${season.overlapping_seasons.length > 0 ? styles.overlapping : ''}`}
                    style={{ left: `${bar.leftPercent}%`, width: `${bar.widthPercent}%` }}
                  />
                </div>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  )
}
