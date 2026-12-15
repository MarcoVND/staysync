import { hotelClient, type HotelRole } from '../../shared/auth'

export interface LocationOption {
  id: number
  name: string
}

/** A row of `GET /api/usuarios`. */
export interface UserSummary {
  id: number
  full_name: string
  email: string
  role: HotelRole
  /** Only housekeeping has one. */
  location: LocationOption | null
  is_active: boolean
  last_login_at: string | null
  /** No password yet: the invitation link has not been used. */
  pending_activation: boolean
}

export interface UserPage {
  items: UserSummary[]
  total: number
  page: number
  page_size: number
}

export type UserStatusFilter = 'active' | 'inactive' | 'pending'

export interface UserListParams {
  page: number
  pageSize: number
  role: HotelRole | ''
  status: UserStatusFilter | ''
}

export interface NewUserInput {
  full_name: string
  email: string
  role: HotelRole
  /** Required for housekeeping, absent for the other roles. */
  location_id: number | null
}

export const usersQueryKeys = {
  all: ['users'] as const,
  list: (params: UserListParams) => ['users', 'list', params] as const,
  locations: ['locations', 'active'] as const,
}

export function fetchUsers(params: UserListParams): Promise<UserPage> {
  const query = new URLSearchParams({
    page: String(params.page),
    page_size: String(params.pageSize),
  })
  if (params.role) query.set('role', params.role)
  if (params.status) query.set('status', params.status)
  return hotelClient.request<UserPage>(`/usuarios?${query.toString()}`)
}

export function createUser(input: NewUserInput): Promise<UserSummary> {
  return hotelClient.request<UserSummary>('/usuarios', { method: 'POST', body: input })
}

export function resendInvitation(userId: number): Promise<undefined> {
  return hotelClient.request<undefined>(`/usuarios/${userId}/reenviar-invitacion`, {
    method: 'POST',
  })
}

export function fetchLocations(): Promise<LocationOption[]> {
  return hotelClient.request<LocationOption[]>('/locaciones')
}
