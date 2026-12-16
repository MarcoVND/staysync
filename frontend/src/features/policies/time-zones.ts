/** A Mexican time zone with the name people know it by (the IANA name alone says little to a manager). */
export interface MexicanTimeZone {
  id: string
  label: string
}

/**
 * The time zones of Mexico, first in the picker. The order is the one of the UI: the Valley of
 * Mexico, then the rest by relevance.
 */
export const MEXICAN_TIME_ZONES: readonly MexicanTimeZone[] = [
  { id: 'America/Mexico_City', label: 'Centro de México (Ciudad de México)' },
  { id: 'America/Cancun', label: 'Quintana Roo (Cancún)' },
  { id: 'America/Merida', label: 'Yucatán (Mérida)' },
  { id: 'America/Monterrey', label: 'Nuevo León (Monterrey)' },
  { id: 'America/Chihuahua', label: 'Chihuahua' },
  { id: 'America/Hermosillo', label: 'Sonora (Hermosillo)' },
  { id: 'America/Mazatlan', label: 'Sinaloa (Mazatlán)' },
  { id: 'America/Tijuana', label: 'Baja California (Tijuana)' },
  { id: 'America/Matamoros', label: 'Tamaulipas (Matamoros)' },
  { id: 'America/Ojinaga', label: 'Chihuahua (Ojinaga)' },
  { id: 'America/Ciudad_Juarez', label: 'Chihuahua (Ciudad Juárez)' },
  { id: 'America/Bahia_Banderas', label: 'Nayarit (Bahía de Banderas)' },
]

export interface TimeZoneOption {
  id: string
  /** What the picker shows: the common name and the IANA name. */
  label: string
  isMexican: boolean
}

/** The zones the browser knows (the same IANA database the API validates against). */
export function supportedTimeZones(): string[] {
  const intl = Intl as typeof Intl & { supportedValuesOf?: (key: 'timeZone') => string[] }
  return intl.supportedValuesOf?.('timeZone') ?? []
}

/**
 * Every time zone for the picker: the Mexican ones first (only those the browser supports, plus
 * `current` so a saved zone is never missing), then the rest in alphabetical order.
 */
export function timeZoneOptions(
  supported: readonly string[] = supportedTimeZones(),
  current?: string,
): TimeZoneOption[] {
  const known = new Set(supported)
  const mexican = MEXICAN_TIME_ZONES.filter((zone) => known.has(zone.id) || zone.id === current)
  const mexicanIds = new Set(mexican.map((zone) => zone.id))
  const others = [...known, ...(current && !known.has(current) ? [current] : [])]
    .filter((id) => !mexicanIds.has(id))
    .sort((first, second) => first.localeCompare(second))
  return [
    ...mexican.map((zone) => ({ id: zone.id, label: `${zone.label} · ${zone.id}`, isMexican: true })),
    ...others.map((id) => ({ id, label: id, isMexican: false })),
  ]
}

function normalized(text: string): string {
  return text
    .normalize('NFD')
    .replace(/\p{Diacritic}/gu, '')
    .toLowerCase()
    .replace(/_/g, ' ')
}

/** The options that match what was typed (by name or IANA id, ignoring accents and case). The `keep` zone always stays. */
export function searchTimeZones(
  options: readonly TimeZoneOption[],
  query: string,
  keep?: string,
): TimeZoneOption[] {
  const terms = normalized(query).split(/\s+/).filter(Boolean)
  if (terms.length === 0) return [...options]
  return options.filter((option) => {
    if (option.id === keep) return true
    const text = normalized(option.label)
    return terms.every((term) => text.includes(term))
  })
}
