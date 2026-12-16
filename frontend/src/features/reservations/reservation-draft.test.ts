import { describe, expect, it } from 'vitest'

import { freeRoom } from './reservations-test-helpers'
import {
  capacityLevel,
  draftFromSearchParams,
  draftSnapshot,
  EMPTY_DRAFT,
  stayOf,
  stayRequestOf,
} from './reservation-draft'

const params = (query: string) => new URLSearchParams(query)

describe('draftFromSearchParams', () => {
  it('reads the stay, the rooms and the people that the availability screen sends', () => {
    const draft = draftFromSearchParams(
      params('llegada=2026-03-10&salida=2026-03-13&habitaciones=1,2&personas=3'),
    )

    expect(stayOf(draft)).toEqual({ checkIn: '2026-03-10', checkOut: '2026-03-13', nights: 3 })
    expect(draft.rooms).toEqual([
      { roomId: 1, guests: 3 },
      { roomId: 2, guests: 3 },
    ])
    expect(draft.defaultGuests).toBe(3)
  })

  it('ignores what is not valid: wrong dates, repeated or non numeric rooms, fewer than one person', () => {
    const draft = draftFromSearchParams(
      params('llegada=pronto&salida=2026-03-13&habitaciones=1,1,x,-4,0&personas=0'),
    )

    expect(draft.range).toBeUndefined()
    expect(draft.rooms).toEqual([{ roomId: 1, guests: 1 }])
    expect(draft.defaultGuests).toBe(1)
  })

  it('starts empty without parameters', () => {
    expect(draftSnapshot(draftFromSearchParams(params('')))).toBe(draftSnapshot(EMPTY_DRAFT))
  })
})

describe('stayOf', () => {
  it('needs a check-out after the check-in and at most 92 nights', () => {
    const draftWith = (query: string) => draftFromSearchParams(params(query))

    expect(stayOf(draftWith('llegada=2026-03-10&salida=2026-03-10'))).toBeNull()
    expect(stayOf(draftWith('llegada=2026-03-10&salida=2026-03-09'))).toBeNull()
    expect(stayOf(draftWith('llegada=2026-03-10&salida=2026-09-10'))).toBeNull()
    expect(stayOf(draftWith('llegada=2026-03-10&salida=2026-03-11'))?.nights).toBe(1)
  })
})

describe('capacityLevel', () => {
  const room = freeRoom({ included_capacity: 2, max_capacity: 4 })

  it.each([
    [1, 'ok'],
    [2, 'ok'],
    [3, 'extra'],
    [4, 'extra'],
    [5, 'over'],
    [0, 'invalid'],
  ] as const)('%i people is %s', (guests, level) => {
    expect(capacityLevel(room, guests)).toBe(level)
  })
})

describe('stayRequestOf', () => {
  it('builds the body the API takes', () => {
    const draft = draftFromSearchParams(
      params('llegada=2026-03-10&salida=2026-03-13&habitaciones=2&personas=2'),
    )
    const stay = stayOf(draft)
    if (!stay) throw new Error('The stay should be valid')

    expect(stayRequestOf(draft, stay)).toEqual({
      check_in: '2026-03-10',
      check_out: '2026-03-13',
      rooms: [{ room_id: 2, guests: 2 }],
    })
  })
})
