import { describe, expect, it } from 'vitest'

import { fromHotelLocalInput, toHotelLocalInput } from './check-in-time'

describe('check-in time', () => {
  it('shows an instant on the clock of the hotel', () => {
    const instant = new Date('2026-01-01T08:00:00Z')

    expect(toHotelLocalInput(instant, 'America/Mexico_City')).toBe('2026-01-01T02:00')
    expect(toHotelLocalInput(instant, 'Pacific/Auckland')).toBe('2026-01-01T21:00')
  })

  it('turns what was typed on the clock of the hotel into the instant', () => {
    expect(fromHotelLocalInput('2026-01-01T02:30', 'America/Mexico_City')).toBe(
      '2026-01-01T08:30:00.000Z',
    )
    expect(fromHotelLocalInput('2026-07-01T14:00', 'America/New_York')).toBe(
      '2026-07-01T18:00:00.000Z',
    )
  })

  it('round-trips and rejects what is not a date', () => {
    const local = '2026-03-10T15:45'

    const iso = fromHotelLocalInput(local, 'America/Mexico_City')

    expect(iso).not.toBeNull()
    expect(toHotelLocalInput(new Date(iso ?? ''), 'America/Mexico_City')).toBe(local)
    expect(fromHotelLocalInput('', 'America/Mexico_City')).toBeNull()
  })
})
