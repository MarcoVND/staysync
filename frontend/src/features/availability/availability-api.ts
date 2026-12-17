import { hotelClient } from '../../shared/auth'
import type { ReservationStatus, RoomStatus } from '../../shared/design-system'
import type { RoomCategory } from '../../shared/room-kind'

/** The longest range the API answers (HU-12): about three months. */
export const MAX_AVAILABILITY_NIGHTS = 92

export interface AvailabilityFilters {
  /** The nights `[checkIn, checkOut)` as `YYYY-MM-DD`. */
  checkIn: string
  checkOut: string
  guests: number
  /** Empty string = every location / type. */
  locationId: string
  roomTypeId: string
  /** The reservation being changed (HU-15): its own rooms count as free. */
  excludeReservationId?: number
}

/** A free room of `GET /api/disponibilidad`. Amounts are decimal strings. */
export interface AvailableRoom {
  id: number
  code: string
  location: { id: number; name: string }
  room_type: { id: number; name: string; category: RoomCategory }
  included_capacity: number
  max_capacity: number
  /** The average night of the stay, people included. */
  nightly_rate: string
  estimated_total: string
}

export interface AvailabilityResponse {
  check_in: string
  check_out: string
  nights: number
  guests: number
  rooms: AvailableRoom[]
}

export interface CalendarBooking {
  reservation_id: number
  folio: string
  status: ReservationStatus
  guest_name: string
  check_in: string
  check_out: string
}

export interface CalendarRoom {
  id: number
  code: string
  room_type: { id: number; name: string; category: RoomCategory }
  status: RoomStatus
  is_out_of_service: boolean
  bookings: CalendarBooking[]
}

export interface CalendarLocation {
  id: number
  name: string
  rooms: CalendarRoom[]
}

export interface CalendarResponse {
  check_in: string
  check_out: string
  locations: CalendarLocation[]
}

export interface OptionRecord {
  id: number
  name: string
  category?: RoomCategory
}

export const availabilityQueryKeys = {
  all: ['availability'] as const,
  search: (filters: AvailabilityFilters) => ['availability', 'search', filters] as const,
  // The calendar does not depend on the people: changing them does not refetch it.
  calendar: ({ checkIn, checkOut, locationId, roomTypeId }: AvailabilityFilters) =>
    ['availability', 'calendar', { checkIn, checkOut, locationId, roomTypeId }] as const,
  // Under the prefixes of the catalogs, so saving a location or a type refreshes these lists.
  locations: ['locations', 'active'] as const,
  roomTypes: ['room-types', 'active'] as const,
}

function queryString(filters: AvailabilityFilters, withGuests: boolean): string {
  const params = new URLSearchParams({ check_in: filters.checkIn, check_out: filters.checkOut })
  if (withGuests) params.set('guests', String(filters.guests))
  if (filters.locationId !== '') params.set('location_id', filters.locationId)
  if (filters.roomTypeId !== '') params.set('room_type_id', filters.roomTypeId)
  if (withGuests && filters.excludeReservationId !== undefined) {
    params.set('exclude_reservation_id', String(filters.excludeReservationId))
  }
  return params.toString()
}

export function fetchAvailability(filters: AvailabilityFilters): Promise<AvailabilityResponse> {
  return hotelClient.request<AvailabilityResponse>(`/disponibilidad?${queryString(filters, true)}`)
}

export function fetchCalendar(filters: AvailabilityFilters): Promise<CalendarResponse> {
  return hotelClient.request<CalendarResponse>(`/calendario?${queryString(filters, false)}`)
}

/** Active locations and types, readable by the receptionist too (the catalogs ask for the closed ones). */
export function fetchActiveLocations(): Promise<OptionRecord[]> {
  return hotelClient.request<OptionRecord[]>('/locaciones')
}

export function fetchActiveRoomTypes(): Promise<OptionRecord[]> {
  return hotelClient.request<OptionRecord[]>('/tipos-habitacion')
}
