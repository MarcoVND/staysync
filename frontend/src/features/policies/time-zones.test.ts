import { describe, expect, it } from 'vitest'

import {
  MEXICAN_TIME_ZONES,
  searchTimeZones,
  supportedTimeZones,
  timeZoneOptions,
} from './time-zones'

const SUPPORTED = [
  'Europe/Madrid',
  'America/Cancun',
  'America/Bogota',
  'America/Mexico_City',
  'Asia/Tokyo',
  'America/Tijuana',
]

describe('timeZoneOptions', () => {
  it('puts the time zones of Mexico first, in the order of the UI, then the rest alphabetically', () => {
    const options = timeZoneOptions(SUPPORTED)

    expect(options.map((option) => option.id)).toEqual([
      'America/Mexico_City',
      'America/Cancun',
      'America/Tijuana',
      'America/Bogota',
      'Asia/Tokyo',
      'Europe/Madrid',
    ])
    expect(options.map((option) => option.isMexican)).toEqual([true, true, true, false, false, false])
  })

  it('names the Mexican zones the way people know them, next to the IANA name', () => {
    const [first] = timeZoneOptions(SUPPORTED)

    expect(first?.label).toBe('Centro de México (Ciudad de México) · America/Mexico_City')
  })

  it('keeps a saved zone the browser does not list, so it never disappears', () => {
    const options = timeZoneOptions(SUPPORTED, 'America/Ciudad_Juarez')

    expect(options.some((option) => option.id === 'America/Ciudad_Juarez')).toBe(true)
    expect(timeZoneOptions(SUPPORTED, 'Etc/Custom').some((option) => option.id === 'Etc/Custom')).toBe(true)
  })

  it('lists the zones of Mexico of the product first with the real browser data', () => {
    const options = timeZoneOptions(supportedTimeZones())

    expect(options.length).toBeGreaterThan(100)
    expect(options[0]?.id).toBe('America/Mexico_City')
    const expectedFirst = MEXICAN_TIME_ZONES.map((zone) => zone.id).filter((id) =>
      supportedTimeZones().includes(id),
    )
    expect(options.slice(0, expectedFirst.length).map((option) => option.id)).toEqual(expectedFirst)
    expect(options.slice(expectedFirst.length).every((option) => !option.isMexican)).toBe(true)
  })
})

describe('searchTimeZones', () => {
  const options = timeZoneOptions(SUPPORTED)

  it('returns everything for an empty search', () => {
    expect(searchTimeZones(options, '   ')).toHaveLength(options.length)
  })

  it('finds by the common name or the IANA name, ignoring accents, case and underscores', () => {
    expect(searchTimeZones(options, 'cancún').map((option) => option.id)).toEqual(['America/Cancun'])
    expect(searchTimeZones(options, 'MEXICO city').map((option) => option.id)).toEqual([
      'America/Mexico_City',
    ])
    expect(searchTimeZones(options, 'tokyo').map((option) => option.id)).toEqual(['Asia/Tokyo'])
  })

  it('needs every word of the search', () => {
    expect(searchTimeZones(options, 'america bogota').map((option) => option.id)).toEqual([
      'America/Bogota',
    ])
    expect(searchTimeZones(options, 'america tokyo')).toEqual([])
  })

  it('never drops the zone that is chosen', () => {
    expect(searchTimeZones(options, 'tokyo', 'Europe/Madrid').map((option) => option.id)).toEqual([
      'Asia/Tokyo',
      'Europe/Madrid',
    ])
  })
})
