/** An instant: a Date or an ISO 8601 string as the API sends it (e.g. `2026-03-01T15:30:00Z`). */
export type Instant = Date | string

/** IANA time zone of the hotel, e.g. `America/Mexico_City` (comes from `hotel_timezone`). */
export type TimeZone = string

const LOCALE = 'es-MX'

function toDate(instant: Instant): Date {
  const date = instant instanceof Date ? instant : new Date(instant)
  if (Number.isNaN(date.getTime())) throw new RangeError(`Invalid date: ${String(instant)}`)
  return date
}

function formatter(timeZone: TimeZone, options: Intl.DateTimeFormatOptions): Intl.DateTimeFormat {
  return new Intl.DateTimeFormat(LOCALE, { timeZone, ...options })
}

/** `1 mar 2026` in the hotel time zone. */
export function formatDate(instant: Instant, timeZone: TimeZone): string {
  return formatter(timeZone, { day: 'numeric', month: 'short', year: 'numeric' })
    .format(toDate(instant))
    .replace(/\./g, '')
}

/** `domingo, 1 de marzo de 2026` in the hotel time zone. */
export function formatLongDate(instant: Instant, timeZone: TimeZone): string {
  return formatter(timeZone, { dateStyle: 'full' }).format(toDate(instant))
}

/** `09:30` (24 hours) in the hotel time zone. */
export function formatTime(instant: Instant, timeZone: TimeZone): string {
  return formatter(timeZone, { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }).format(
    toDate(instant),
  )
}

/** `1 mar 2026, 09:30` in the hotel time zone. */
export function formatDateTime(instant: Instant, timeZone: TimeZone): string {
  return `${formatDate(instant, timeZone)}, ${formatTime(instant, timeZone)}`
}

/**
 * A calendar date as the API sends it (`2026-03-29`, no time and no zone) written as `29 mar 2026`.
 * It is the same day in every time zone, so it is never shifted by the hotel's zone.
 */
export function formatCalendarDate(calendarDate: string): string {
  return formatDate(`${calendarDate}T12:00:00Z`, 'UTC')
}
