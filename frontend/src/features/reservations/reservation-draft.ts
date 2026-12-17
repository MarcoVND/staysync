import type { DateRange } from '../../shared/design-system'
import type { Guest } from '../guests/guests-api'
import { EMPTY_GUEST_FORM_VALUES, type GuestFormValues } from '../guests/guest-form-schema'
import type { AvailableRoom } from '../availability/availability-api'
import { MAX_AVAILABILITY_NIGHTS } from '../availability/availability-api'
import {
  fromIsoDate,
  nightsBetween,
  toIsoDate,
} from '../availability/availability-dates'
import type {
  ReservationDetail,
  ReservationSource,
  RoomRequest,
  StayRequest,
} from './reservations-api'

/** A room chosen in step 1. `code` is remembered so a room that is no longer free can still be named. */
export interface DraftRoom {
  roomId: number
  /** People in this room; `0` while the field is empty. */
  guests: number
  code?: string
}

export type GuestMode = 'existing' | 'new'

/** Everything the receptionist captured in the three steps. */
export interface ReservationDraft {
  range: DateRange | undefined
  rooms: DraftRoom[]
  /** People proposed when a room is added (the availability screen sends it). */
  defaultGuests: number
  guestMode: GuestMode
  existingGuest: Guest | null
  newGuest: GuestFormValues
  source: ReservationSource | ''
}

export const EMPTY_DRAFT: ReservationDraft = {
  range: undefined,
  rooms: [],
  defaultGuests: 1,
  guestMode: 'existing',
  existingGuest: null,
  newGuest: EMPTY_GUEST_FORM_VALUES,
  source: '',
}

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/

function validIsoDate(value: string | null): string | null {
  if (value === null || !ISO_DATE.test(value)) return null
  return Number.isNaN(fromIsoDate(value).getTime()) ? null : value
}

/** The draft the availability screen asks for: `?llegada=&salida=&habitaciones=1,2&personas=N`. */
export function draftFromSearchParams(params: URLSearchParams): ReservationDraft {
  const checkIn = validIsoDate(params.get('llegada'))
  const checkOut = validIsoDate(params.get('salida'))
  const parsedGuests = Number(params.get('personas'))
  const defaultGuests = Number.isInteger(parsedGuests) && parsedGuests >= 1 ? parsedGuests : 1
  const roomIds = (params.get('habitaciones') ?? '')
    .split(',')
    .map(Number)
    .filter((id) => Number.isInteger(id) && id > 0)
  return {
    ...EMPTY_DRAFT,
    range:
      checkIn && checkOut ? { from: fromIsoDate(checkIn), to: fromIsoDate(checkOut) } : undefined,
    rooms: [...new Set(roomIds)].map((roomId) => ({ roomId, guests: defaultGuests })),
    defaultGuests,
  }
}

/** The stay the reservation has now (HU-15): the rooms it still holds, with their dates and people. */
export function draftFromReservation(reservation: ReservationDetail): ReservationDraft {
  const held = reservation.rooms.filter((room) => room.released_at === null)
  const checkIns = held.map((room) => room.check_in_date).sort()
  const checkOuts = held.map((room) => room.check_out_date).sort()
  const checkIn = checkIns[0]
  const checkOut = checkOuts[checkOuts.length - 1]
  return {
    ...EMPTY_DRAFT,
    range:
      checkIn !== undefined && checkOut !== undefined
        ? { from: fromIsoDate(checkIn), to: fromIsoDate(checkOut) }
        : undefined,
    rooms: held.map((room) => ({
      roomId: room.room_id,
      guests: room.guests_count,
      code: room.room_code,
    })),
  }
}

export interface Stay {
  checkIn: string
  checkOut: string
  nights: number
}

/** The nights asked for, or `null` while the range is incomplete or longer than the API answers. */
export function stayOf(draft: ReservationDraft): Stay | null {
  const { from, to } = draft.range ?? {}
  if (!from || !to) return null
  const checkIn = toIsoDate(from)
  const checkOut = toIsoDate(to)
  const nights = nightsBetween(checkIn, checkOut)
  if (nights < 1 || nights > MAX_AVAILABILITY_NIGHTS) return null
  return { checkIn, checkOut, nights }
}

export type CapacityLevel = 'ok' | 'extra' | 'over' | 'invalid'

/** Whether the people fit: within what the price includes, over it (extra people pay), or over the maximum (blocked). */
export function capacityLevel(room: AvailableRoom, guests: number): CapacityLevel {
  if (!Number.isInteger(guests) || guests < 1) return 'invalid'
  if (guests > room.max_capacity) return 'over'
  return guests > room.included_capacity ? 'extra' : 'ok'
}

export function stayRequestOf(draft: ReservationDraft, stay: Stay): StayRequest {
  const rooms: RoomRequest[] = draft.rooms.map((room) => ({
    room_id: room.roomId,
    guests: room.guests,
  }))
  return { check_in: stay.checkIn, check_out: stay.checkOut, rooms }
}

/** What identifies the capture, to know whether leaving would lose something. */
export function draftSnapshot(draft: ReservationDraft): string {
  return JSON.stringify({
    from: draft.range?.from ? toIsoDate(draft.range.from) : null,
    to: draft.range?.to ? toIsoDate(draft.range.to) : null,
    rooms: draft.rooms,
    guestMode: draft.guestMode,
    existingGuest: draft.existingGuest?.id ?? null,
    newGuest: draft.newGuest,
    source: draft.source,
  })
}
