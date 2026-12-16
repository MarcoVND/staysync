import { describe, expect, it } from 'vitest'

import {
  addDaysToIso,
  eachNight,
  hotelToday,
  nightsBetween,
  placeBar,
} from './availability-dates'

describe('availability dates', () => {
  it('counts the nights of [check-in, check-out)', () => {
    expect(nightsBetween('2026-03-10', '2026-03-13')).toBe(3)
    expect(eachNight('2026-03-30', '2026-04-02')).toEqual(['2026-03-30', '2026-03-31', '2026-04-01'])
    expect(addDaysToIso('2026-02-27', 3)).toBe('2026-03-02')
  })

  it('takes today from the time zone of the hotel, not from the browser', () => {
    const instant = new Date('2026-03-10T03:00:00Z') // still the 9th in Mexico City
    expect(hotelToday('America/Mexico_City', instant)).toBe('2026-03-09')
    expect(hotelToday('UTC', instant)).toBe('2026-03-10')
  })

  it('places a bar by columns and cuts it at the edges of the range', () => {
    const range = ['2026-03-10', '2026-03-20'] as const
    expect(placeBar({ check_in: '2026-03-12', check_out: '2026-03-15' }, ...range)).toEqual({
      startColumn: 2,
      span: 3,
      clippedStart: false,
      clippedEnd: false,
    })
    expect(placeBar({ check_in: '2026-03-08', check_out: '2026-03-12' }, ...range)).toEqual({
      startColumn: 0,
      span: 2,
      clippedStart: true,
      clippedEnd: false,
    })
    expect(placeBar({ check_in: '2026-03-18', check_out: '2026-03-25' }, ...range)).toEqual({
      startColumn: 8,
      span: 2,
      clippedStart: false,
      clippedEnd: true,
    })
  })

  it('ignores a stay that shares no night with the range', () => {
    expect(placeBar({ check_in: '2026-03-05', check_out: '2026-03-10' }, '2026-03-10', '2026-03-20')).toBeNull()
    expect(placeBar({ check_in: '2026-03-20', check_out: '2026-03-22' }, '2026-03-10', '2026-03-20')).toBeNull()
  })
})
