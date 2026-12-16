import { describe, expect, it } from 'vitest'

import { currentYearIn, timelineBar, timelineYears } from './season-timeline'
import { seasonSummary } from './seasons-test-helpers'

describe('timelineBar', () => {
  it('places a season inside the year as percentages of it', () => {
    const bar = timelineBar(seasonSummary({ start_date: '2026-01-01', end_date: '2026-01-31' }), 2026)

    expect(bar?.leftPercent).toBe(0)
    expect(bar?.widthPercent).toBeCloseTo((31 / 365) * 100)
  })

  it('counts both the first and the last day', () => {
    const oneDay = timelineBar(seasonSummary({ start_date: '2026-12-31', end_date: '2026-12-31' }), 2026)

    expect(oneDay?.widthPercent).toBeCloseTo((1 / 365) * 100)
    expect((oneDay?.leftPercent ?? 0) + (oneDay?.widthPercent ?? 0)).toBeCloseTo(100)
  })

  it('cuts a season that crosses the new year to the part inside the year', () => {
    const season = seasonSummary({ start_date: '2025-12-20', end_date: '2026-01-05' })

    expect(timelineBar(season, 2026)?.widthPercent).toBeCloseTo((5 / 365) * 100)
    expect(timelineBar(season, 2025)?.leftPercent).toBeCloseTo((353 / 365) * 100)
  })

  it('knows a leap year has 366 days', () => {
    const bar = timelineBar(seasonSummary({ start_date: '2028-01-01', end_date: '2028-12-31' }), 2028)

    expect(bar).toEqual({ leftPercent: 0, widthPercent: 100 })
  })

  it('returns nothing for a season outside the year', () => {
    expect(timelineBar(seasonSummary(), 2027)).toBeNull()
    expect(timelineBar(seasonSummary(), 2025)).toBeNull()
  })
})

describe('timelineYears', () => {
  it('offers the years around today', () => {
    expect(timelineYears([], 2026)).toEqual([2025, 2026, 2027, 2028])
  })

  it('reaches the years of every season', () => {
    const far = seasonSummary({ start_date: '2024-12-30', end_date: '2030-01-02' })

    expect(timelineYears([far], 2026)).toEqual([2024, 2025, 2026, 2027, 2028, 2029, 2030])
  })
})

describe('currentYearIn', () => {
  it('uses the time zone of the hotel to decide the year', () => {
    const newYearInUtc = new Date('2027-01-01T03:00:00Z')

    expect(currentYearIn('UTC', newYearInUtc)).toBe(2027)
    expect(currentYearIn('America/Mexico_City', newYearInUtc)).toBe(2026)
  })
})
