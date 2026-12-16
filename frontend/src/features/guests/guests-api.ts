import { hotelClient } from '../../shared/auth'
import type { ReservationStatus } from '../../shared/design-system'

/** A guest of `/api/huespedes`. The email is optional: without it the receipt is printed. */
export interface Guest {
  id: number
  full_name: string
  phone: string
  email: string | null
  origin: string | null
  notes: string | null
  created_at: string
}

/** One reservation in the history of a guest: its dates span every room it holds. */
export interface GuestReservation {
  reservation_id: number
  folio: string
  status: ReservationStatus
  check_in: string
  check_out: string
  room_codes: string[]
  created_at: string
}

export interface GuestDetail extends Guest {
  reservations: GuestReservation[]
}

/** The fields of a guest as the API takes them. */
export interface GuestInput {
  full_name: string
  phone: string
  email: string | null
  origin: string | null
  notes: string | null
}

export const guestsQueryKeys = {
  all: ['guests'] as const,
  search: (query: string) => ['guests', 'search', query] as const,
  detail: (guestId: number) => ['guests', 'detail', guestId] as const,
}

export function searchGuests(query: string): Promise<Guest[]> {
  const params = new URLSearchParams()
  if (query.trim() !== '') params.set('q', query.trim())
  const suffix = params.size > 0 ? `?${params.toString()}` : ''
  return hotelClient.request<Guest[]>(`/huespedes${suffix}`)
}

export function fetchGuest(guestId: number): Promise<GuestDetail> {
  return hotelClient.request<GuestDetail>(`/huespedes/${String(guestId)}`)
}

export function updateGuest(guestId: number, input: GuestInput): Promise<Guest> {
  return hotelClient.request<Guest>(`/huespedes/${String(guestId)}`, {
    method: 'PATCH',
    body: input,
  })
}
