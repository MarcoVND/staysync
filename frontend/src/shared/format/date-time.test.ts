import { describe, expect, it } from 'vitest'

import { formatCalendarDate, formatDate, formatDateTime, formatLongDate, formatTime } from './date-time'

const MEXICO_CITY = 'America/Mexico_City'
// 03:30 UTC on 1 March is 21:30 on 28 February in Mexico City (UTC-6).
const LATE_EVENING_UTC = '2026-03-01T03:30:00Z'

describe('date and time formatting in the hotel time zone', () => {
  it('uses the hotel time zone to decide the calendar day', () => {
    expect(formatDate(LATE_EVENING_UTC, MEXICO_CITY)).toBe('28 feb 2026')
    expect(formatDate(LATE_EVENING_UTC, 'UTC')).toBe('1 mar 2026')
  })

  it('formats the time with 24 hours', () => {
    expect(formatTime(LATE_EVENING_UTC, MEXICO_CITY)).toBe('21:30')
    expect(formatTime(new Date('2026-03-01T06:05:00Z'), MEXICO_CITY)).toBe('00:05')
  })

  it('joins date and time', () => {
    expect(formatDateTime(LATE_EVENING_UTC, MEXICO_CITY)).toBe('28 feb 2026, 21:30')
  })

  it('writes the long date in Spanish', () => {
    expect(formatLongDate(LATE_EVENING_UTC, MEXICO_CITY)).toBe('sábado, 28 de febrero de 2026')
  })

  it('rejects invalid dates', () => {
    expect(() => formatDate('nope', MEXICO_CITY)).toThrow(RangeError)
  })

  it('writes a calendar date without moving it to another day', () => {
    expect(formatCalendarDate('2026-03-29')).toBe('29 mar 2026')
    expect(formatCalendarDate('2026-12-31')).toBe('31 dic 2026')
  })
})
