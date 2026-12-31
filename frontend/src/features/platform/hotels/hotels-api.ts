import { panelClient } from '../../../shared/auth'
import type { HotelStatus } from '../../../shared/design-system'

/** A row of `GET /api/plataforma/hoteles`. */
export interface PlatformHotel {
  id: number
  name: string
  /** The identifier of the hotel; it never changes after the hotel is created. */
  slug: string
  status: HotelStatus
  contact_email: string | null
  contact_phone: string | null
  created_at: string
}

export interface PlatformHotelPage {
  items: PlatformHotel[]
  total: number
  page: number
  page_size: number
}

export interface HotelManager {
  id: number
  full_name: string
  email: string
  is_active: boolean
  last_login_at: string | null
  /** False until the manager uses their invitation link. */
  has_password: boolean
}

export interface PlatformLogEntry {
  id: number
  action: string
  entity_type: string
  entity_id: number | null
  /** `null` for automatic actions of the platform. */
  actor_name: string | null
  old_values: Record<string, unknown> | null
  new_values: Record<string, unknown> | null
  created_at: string
}

/** `GET /api/plataforma/hoteles/{id}`: never reservations, guests or payments. */
export interface PlatformHotelDetail extends PlatformHotel {
  managers: HotelManager[]
  /** The 50 most recent entries of the platform log about the hotel, newest first. */
  history: PlatformLogEntry[]
}

export interface HotelListParams {
  page: number
  pageSize: number
  search: string
  status: HotelStatus | ''
}

/** `PATCH /api/plataforma/hoteles/{id}`: an empty contact field is sent as `null` (cleared). */
export interface HotelUpdateInput {
  name: string
  contact_email: string | null
  contact_phone: string | null
}

export const platformHotelsQueryKeys = {
  all: ['platform', 'hotels'] as const,
  list: (params: HotelListParams) => ['platform', 'hotels', 'list', params] as const,
  detail: (hotelId: number) => ['platform', 'hotels', 'detail', hotelId] as const,
}

export function fetchPlatformHotels(params: HotelListParams): Promise<PlatformHotelPage> {
  const query = new URLSearchParams({
    page: String(params.page),
    page_size: String(params.pageSize),
  })
  if (params.search) query.set('search', params.search)
  if (params.status) query.set('status', params.status)
  return panelClient.request<PlatformHotelPage>(`/plataforma/hoteles?${query.toString()}`)
}

export function fetchPlatformHotel(hotelId: number): Promise<PlatformHotelDetail> {
  return panelClient.request<PlatformHotelDetail>(`/plataforma/hoteles/${hotelId}`)
}

export function updatePlatformHotel(hotelId: number, input: HotelUpdateInput): Promise<PlatformHotelDetail> {
  return panelClient.request<PlatformHotelDetail>(`/plataforma/hoteles/${hotelId}`, {
    method: 'PATCH',
    body: input,
  })
}

/** `POST /api/plataforma/hoteles`: the hotel and its first manager, created together or not at all. */
export interface NewHotelInput {
  name: string
  slug: string
  timezone: string
  status: 'trial' | 'active'
  contact_email: string | null
  contact_phone: string | null
  manager_full_name: string
  manager_email: string
}

export function createPlatformHotel(input: NewHotelInput): Promise<PlatformHotelDetail> {
  return panelClient.request<PlatformHotelDetail>('/plataforma/hoteles', { method: 'POST', body: input })
}

/** The three status changes of HU-40; each answers the updated detail. */
export type HotelStatusAction = 'suspender' | 'reactivar' | 'cancelar'

export interface HotelStatusChangeInput {
  reason: string | null
  /** Only to cancel: the hotel's identifier, typed as confirmation. */
  confirmation?: string
}

export function changePlatformHotelStatus(
  hotelId: number,
  action: HotelStatusAction,
  input: HotelStatusChangeInput,
): Promise<PlatformHotelDetail> {
  return panelClient.request<PlatformHotelDetail>(`/plataforma/hoteles/${hotelId}/${action}`, {
    method: 'POST',
    body: input,
  })
}

/** HU-41: another manager for the hotel (super admin). */
export function invitePlatformHotelManager(
  hotelId: number,
  input: { full_name: string; email: string },
): Promise<PlatformHotelDetail> {
  return panelClient.request<PlatformHotelDetail>(`/plataforma/hoteles/${hotelId}/gerentes`, {
    method: 'POST',
    body: input,
  })
}

/** HU-41: a new setup link for a manager without a password; the previous one stops working. */
export function resendPlatformManagerInvitation(
  hotelId: number,
  userId: number,
): Promise<PlatformHotelDetail> {
  return panelClient.request<PlatformHotelDetail>(
    `/plataforma/hoteles/${hotelId}/gerentes/${userId}/reenviar-invitacion`,
    { method: 'POST' },
  )
}
