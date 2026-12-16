import { addDays, differenceInCalendarDays, format, parseISO } from 'date-fns'

const ISO_FORMAT = 'yyyy-MM-dd'

export function toIsoDate(date: Date): string {
  return format(date, ISO_FORMAT)
}

/** A `YYYY-MM-DD` date as a local Date at midnight (no time zone shifts). */
export function fromIsoDate(isoDate: string): Date {
  return parseISO(isoDate)
}

/** Today in the hotel's time zone, as `YYYY-MM-DD` (it can differ from the browser's day). */
export function hotelToday(timeZone: string, now: Date = new Date()): string {
  return new Intl.DateTimeFormat('en-CA', {
    timeZone,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(now)
}

export function addDaysToIso(isoDate: string, days: number): string {
  return toIsoDate(addDays(fromIsoDate(isoDate), days))
}

export function nightsBetween(checkIn: string, checkOut: string): number {
  return differenceInCalendarDays(fromIsoDate(checkOut), fromIsoDate(checkIn))
}

/** Every night of `[checkIn, checkOut)`. */
export function eachNight(checkIn: string, checkOut: string): string[] {
  return Array.from({ length: Math.max(0, nightsBetween(checkIn, checkOut)) }, (_, offset) =>
    addDaysToIso(checkIn, offset),
  )
}

export interface BarPlacement {
  /** 0-based column of the first night of the bar inside the range. */
  startColumn: number
  /** Number of nights the bar covers inside the range. */
  span: number
  /** The reservation starts before / ends after the visible range: the bar is cut there. */
  clippedStart: boolean
  clippedEnd: boolean
}

/** Where the stay `[checkIn, checkOut)` falls in the range, or `null` if they share no night. */
export function placeBar(
  stay: { check_in: string; check_out: string },
  rangeStart: string,
  rangeEnd: string,
): BarPlacement | null {
  const visibleStart = stay.check_in > rangeStart ? stay.check_in : rangeStart
  const visibleEnd = stay.check_out < rangeEnd ? stay.check_out : rangeEnd
  const span = nightsBetween(visibleStart, visibleEnd)
  if (span <= 0) return null
  return {
    startColumn: nightsBetween(rangeStart, visibleStart),
    span,
    clippedStart: stay.check_in < rangeStart,
    clippedEnd: stay.check_out > rangeEnd,
  }
}
