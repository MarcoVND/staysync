import type { Season } from './seasons-api'

const MS_PER_DAY = 86_400_000

function dayNumber(calendarDate: string): number {
  return Math.floor(Date.parse(`${calendarDate}T00:00:00Z`) / MS_PER_DAY)
}

function daysInYear(year: number): number {
  return dayNumber(`${year + 1}-01-01`) - dayNumber(`${year}-01-01`)
}

export interface TimelineBar {
  /** Where the bar starts and how wide it is, as percentages of the year. */
  leftPercent: number
  widthPercent: number
}

/**
 * The bar of a season in the timeline of `year`: the part of the season inside that year (both ends
 * included), or `null` when the season does not touch it.
 */
export function timelineBar(season: Season, year: number): TimelineBar | null {
  const yearStart = dayNumber(`${year}-01-01`)
  const yearDays = daysInYear(year)
  const first = Math.max(dayNumber(season.start_date), yearStart)
  const last = Math.min(dayNumber(season.end_date), yearStart + yearDays - 1)
  if (last < first) return null
  return {
    leftPercent: ((first - yearStart) / yearDays) * 100,
    widthPercent: ((last - first + 1) / yearDays) * 100,
  }
}

/** The years the selector offers: around today and around every season, so none is out of reach. */
export function timelineYears(seasons: readonly Season[], currentYear: number): number[] {
  const years = [currentYear - 1, currentYear + 2]
  for (const season of seasons) {
    years.push(Number(season.start_date.slice(0, 4)), Number(season.end_date.slice(0, 4)))
  }
  const first = Math.min(...years)
  const last = Math.max(...years)
  return Array.from({ length: last - first + 1 }, (_, index) => first + index)
}

/** The year of today in the time zone of the hotel. */
export function currentYearIn(timeZone: string, now: Date = new Date()): number {
  return Number(new Intl.DateTimeFormat('en-US', { timeZone, year: 'numeric' }).format(now))
}
