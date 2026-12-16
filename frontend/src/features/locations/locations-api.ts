import { hotelClient } from '../../shared/auth'

/** A row of `GET /api/locaciones?include_inactive=true`. */
export interface LocationSummary {
  id: number
  name: string
  address: string
  is_active: boolean
  /** Rooms of the location that are active: they block its deactivation. */
  active_rooms_count: number
}

/** The editable fields, as `POST` and `PATCH /api/locaciones` take them. */
export interface LocationInput {
  name: string
  address: string
}

export const locationsQueryKeys = {
  // `['locations']` is also the prefix of the active-locations list of the users form (HU-03), so
  // invalidating `all` refreshes both.
  all: ['locations'] as const,
  catalog: ['locations', 'catalog'] as const,
}

/** The manager's screen needs the closed locations too, to reactivate them. */
export function fetchLocationCatalog(): Promise<LocationSummary[]> {
  return hotelClient.request<LocationSummary[]>('/locaciones?include_inactive=true')
}

export function createLocation(input: LocationInput): Promise<LocationSummary> {
  return hotelClient.request<LocationSummary>('/locaciones', { method: 'POST', body: input })
}

export function updateLocation(
  locationId: number,
  changes: Partial<LocationInput> & { is_active?: boolean },
): Promise<LocationSummary> {
  return hotelClient.request<LocationSummary>(`/locaciones/${locationId}`, {
    method: 'PATCH',
    body: changes,
  })
}
