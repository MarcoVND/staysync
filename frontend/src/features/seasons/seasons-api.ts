import { hotelClient } from '../../shared/auth'

/** The price of one room type in a season: a decimal string («1200.00»), never a float. */
export interface SeasonRate {
  room_type_id: number
  price_per_night: string
}

/** Another active season whose dates cross this one: a warning, never an error. */
export interface OverlappingSeason {
  id: number
  name: string
  start_date: string
  end_date: string
  priority: number
}

/**
 * A row of `GET /api/temporadas?include_inactive=true`. The dates are calendar days (`2026-03-29`)
 * and both are nights of the season. A room type without a rate uses its base price.
 */
export interface Season {
  id: number
  name: string
  start_date: string
  end_date: string
  priority: number
  is_active: boolean
  rates: SeasonRate[]
  overlapping_seasons: OverlappingSeason[]
}

/** The editable fields, as `POST` and `PATCH /api/temporadas` take them. `rates` replaces all of them. */
export interface SeasonInput {
  name: string
  start_date: string
  end_date: string
  priority: number
  rates: SeasonRate[]
}

export const seasonsQueryKeys = {
  all: ['seasons'] as const,
  catalog: ['seasons', 'catalog'] as const,
}

/** The manager's screen needs the closed seasons too, to reactivate them. */
export function fetchSeasons(): Promise<Season[]> {
  return hotelClient.request<Season[]>('/temporadas?include_inactive=true')
}

export function createSeason(input: SeasonInput): Promise<Season> {
  return hotelClient.request<Season>('/temporadas', { method: 'POST', body: input })
}

export function updateSeason(
  seasonId: number,
  changes: Partial<SeasonInput> & { is_active?: boolean },
): Promise<Season> {
  return hotelClient.request<Season>(`/temporadas/${seasonId}`, { method: 'PATCH', body: changes })
}
