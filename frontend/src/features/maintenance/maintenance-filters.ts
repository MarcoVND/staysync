import type { MaintenanceStatus, SelectOption } from '../../shared/design-system'

export const PAGE_SIZE_OPTIONS = [10, 25, 50] as const
const DEFAULT_PAGE_SIZE = PAGE_SIZE_OPTIONS[0]

/** The filter by status, as the URL says it. Empty: what still needs attention (open and in progress). */
export type StatusFilter = '' | 'abiertos' | 'en-proceso' | 'cerrados' | 'todos'

const STATUSES: Record<StatusFilter, readonly MaintenanceStatus[]> = {
  '': ['open', 'in_progress'],
  abiertos: ['open'],
  'en-proceso': ['in_progress'],
  cerrados: ['closed'],
  todos: [],
}

export const STATUS_OPTIONS: readonly SelectOption[] = [
  { value: '', label: 'Sin cerrar' },
  { value: 'abiertos', label: 'Abiertos' },
  { value: 'en-proceso', label: 'En proceso' },
  { value: 'cerrados', label: 'Cerrados' },
  { value: 'todos', label: 'Todos' },
]

export interface MaintenanceFilters {
  status: StatusFilter
  locationId: string
  page: number
  pageSize: number
}

const KEYS = { status: 'estado', location: 'locacion', page: 'pagina', pageSize: 'por-pagina' } as const

export function statusFilterFrom(value: string | null): StatusFilter {
  return value !== null && Object.hasOwn(STATUSES, value) ? (value as StatusFilter) : ''
}

/** The statuses to ask the API for; none means all of them. */
export function statusesOf(filter: StatusFilter): readonly MaintenanceStatus[] {
  return STATUSES[filter]
}

function positiveInteger(value: string | null, fallback: number): number {
  const parsed = Number(value)
  return Number.isInteger(parsed) && parsed > 0 ? parsed : fallback
}

/** The filters the URL says; anything invalid falls back to the default. */
export function filtersFromSearch(search: URLSearchParams): MaintenanceFilters {
  const pageSize = positiveInteger(search.get(KEYS.pageSize), DEFAULT_PAGE_SIZE)
  const locationId = positiveInteger(search.get(KEYS.location), 0)
  return {
    status: statusFilterFrom(search.get(KEYS.status)),
    locationId: locationId === 0 ? '' : String(locationId),
    page: positiveInteger(search.get(KEYS.page), 1),
    pageSize: (PAGE_SIZE_OPTIONS as readonly number[]).includes(pageSize)
      ? pageSize
      : DEFAULT_PAGE_SIZE,
  }
}

/** Only what differs from the default goes to the URL. */
export function searchFromFilters(filters: MaintenanceFilters): URLSearchParams {
  const search = new URLSearchParams()
  if (filters.status) search.set(KEYS.status, filters.status)
  if (filters.locationId) search.set(KEYS.location, filters.locationId)
  if (filters.page > 1) search.set(KEYS.page, String(filters.page))
  if (filters.pageSize !== DEFAULT_PAGE_SIZE) search.set(KEYS.pageSize, String(filters.pageSize))
  return search
}
