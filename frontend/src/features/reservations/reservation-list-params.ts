import { RESERVATION_STATUSES, type ReservationStatus } from '../../shared/design-system'
import type { ReservationListParams } from './reservations-api'

export const PAGE_SIZE_OPTIONS = [10, 25, 50] as const
export const DEFAULT_PAGE_SIZE = PAGE_SIZE_OPTIONS[0]

// The URL is in Spanish, like the rest of the app (`/reservaciones/nueva?llegada=...`).
const KEYS = {
  status: 'estado',
  dateFrom: 'desde',
  dateTo: 'hasta',
  location: 'locacion',
  query: 'q',
  page: 'pagina',
  pageSize: 'por-pagina',
} as const

function positiveInteger(value: string | null, fallback: number): number {
  const parsed = Number(value)
  return Number.isInteger(parsed) && parsed > 0 ? parsed : fallback
}

/** The list filters the URL says; anything invalid falls back to the default. */
export function paramsFromSearch(search: URLSearchParams): ReservationListParams {
  const statuses = search
    .getAll(KEYS.status)
    .filter((value): value is ReservationStatus =>
      (RESERVATION_STATUSES as readonly string[]).includes(value),
    )
  const pageSize = positiveInteger(search.get(KEYS.pageSize), DEFAULT_PAGE_SIZE)
  return {
    statuses: [...new Set(statuses)],
    dateFrom: search.get(KEYS.dateFrom) ?? '',
    dateTo: search.get(KEYS.dateTo) ?? '',
    locationId: search.get(KEYS.location) ?? '',
    q: search.get(KEYS.query) ?? '',
    page: positiveInteger(search.get(KEYS.page), 1),
    pageSize: (PAGE_SIZE_OPTIONS as readonly number[]).includes(pageSize)
      ? pageSize
      : DEFAULT_PAGE_SIZE,
  }
}

/** The query string of the filters: only what differs from the default, so a clean URL means «everything». */
export function searchFromParams(params: ReservationListParams): URLSearchParams {
  const search = new URLSearchParams()
  for (const status of params.statuses) search.append(KEYS.status, status)
  if (params.dateFrom) search.set(KEYS.dateFrom, params.dateFrom)
  if (params.dateTo) search.set(KEYS.dateTo, params.dateTo)
  if (params.locationId) search.set(KEYS.location, params.locationId)
  if (params.q) search.set(KEYS.query, params.q)
  if (params.page > 1) search.set(KEYS.page, String(params.page))
  if (params.pageSize !== DEFAULT_PAGE_SIZE) search.set(KEYS.pageSize, String(params.pageSize))
  return search
}

export function hasActiveFilters(params: ReservationListParams): boolean {
  return (
    params.statuses.length > 0 ||
    params.dateFrom !== '' ||
    params.dateTo !== '' ||
    params.locationId !== '' ||
    params.q !== ''
  )
}
