/**
 * How a room or a room type is labeled by its category (HU-09). The category ONLY changes the label:
 * deposit, seasons, extra person, check-in/out and cleaning treat an apartment like any room, so
 * nothing outside this module may branch on it. Availability, the calendar, the lists and the
 * reservation detail all use this module, never their own «Departamento» text.
 */
export type RoomCategory = 'room' | 'apartment'

/** The name of each category on screen. */
export const ROOM_CATEGORY_LABELS: Readonly<Record<RoomCategory, string>> = {
  room: 'Habitación',
  apartment: 'Departamento',
}

/** «Habitación» or «Departamento». */
export function roomTypeCategoryLabel(category: RoomCategory): string {
  return ROOM_CATEGORY_LABELS[category]
}

/**
 * The mark a room or a type carries next to its name: «Departamento» for an apartment, nothing for
 * a regular room (that is the default, so it needs no tag).
 */
export function roomKindMark(category: RoomCategory): string | undefined {
  return category === 'apartment' ? ROOM_CATEGORY_LABELS.apartment : undefined
}

/** A type name with its mark, for places without room for a tag (selects): «Loft · Departamento». */
export function roomTypeNameWithKind(name: string, category: RoomCategory): string {
  const mark = roomKindMark(category)
  return mark ? `${name} · ${mark}` : name
}
