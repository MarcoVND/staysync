/** The events of `GET /api/eventos`. The screens refetch: an event only says what changed. */
export const REALTIME_EVENT_TYPES = [
  'reservation.changed',
  'room.status_changed',
  'cleaning_task.changed',
  'maintenance_report.changed',
  'notification.created',
] as const

export type RealtimeEventType = (typeof REALTIME_EVENT_TYPES)[number]

export interface RealtimeEvent {
  id: string
  type: RealtimeEventType
  hotel_id: number
  /** The locations the event concerns; empty when it names none. */
  location_ids: number[]
  /** The reservation, room, cleaning task, maintenance report or notification it is about. */
  entity_id: number
  data: { status?: string; room_id?: number }
  /** The server had to cut the payload to fit its limit: only `type` and `entity_id` are reliable. */
  truncated: boolean
}

function isEventType(value: unknown): value is RealtimeEventType {
  return REALTIME_EVENT_TYPES.some((type) => type === value)
}

/** The event inside the `data` of a message, or `null` if it is not one of ours. */
export function parseRealtimeEvent(data: string): RealtimeEvent | null {
  let raw: unknown
  try {
    raw = JSON.parse(data)
  } catch {
    return null
  }
  if (typeof raw !== 'object' || raw === null) return null
  const candidate = raw as Partial<RealtimeEvent>
  if (!isEventType(candidate.type) || typeof candidate.entity_id !== 'number') return null
  return {
    id: String(candidate.id ?? ''),
    type: candidate.type,
    hotel_id: Number(candidate.hotel_id),
    location_ids: Array.isArray(candidate.location_ids) ? candidate.location_ids : [],
    entity_id: candidate.entity_id,
    data: candidate.data ?? {},
    truncated: candidate.truncated === true,
  }
}
