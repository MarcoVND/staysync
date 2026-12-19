import type { CashCutListParams } from './cash-api'

export const PAGE_SIZE_OPTIONS = [10, 25, 50] as const
export const DEFAULT_PAGE_SIZE = PAGE_SIZE_OPTIONS[0]

// The URL is in Spanish, like the rest of the app.
const KEYS = {
  user: 'recepcionista',
  location: 'locacion',
  dateFrom: 'desde',
  dateTo: 'hasta',
  page: 'pagina',
  pageSize: 'por-pagina',
} as const

function positiveInteger(value: string | null, fallback: number): number {
  const parsed = Number(value)
  return Number.isInteger(parsed) && parsed > 0 ? parsed : fallback
}

/** The history filters the URL says; anything invalid falls back to the default. */
export function cutParamsFromSearch(search: URLSearchParams): CashCutListParams {
  const pageSize = positiveInteger(search.get(KEYS.pageSize), DEFAULT_PAGE_SIZE)
  return {
    userId: search.get(KEYS.user) ?? '',
    locationId: search.get(KEYS.location) ?? '',
    dateFrom: search.get(KEYS.dateFrom) ?? '',
    dateTo: search.get(KEYS.dateTo) ?? '',
    page: positiveInteger(search.get(KEYS.page), 1),
    pageSize: (PAGE_SIZE_OPTIONS as readonly number[]).includes(pageSize)
      ? pageSize
      : DEFAULT_PAGE_SIZE,
  }
}

/** Only what differs from the default goes to the URL, so a clean URL means «everything». */
export function searchFromCutParams(params: CashCutListParams): URLSearchParams {
  const search = new URLSearchParams()
  if (params.userId) search.set(KEYS.user, params.userId)
  if (params.locationId) search.set(KEYS.location, params.locationId)
  if (params.dateFrom) search.set(KEYS.dateFrom, params.dateFrom)
  if (params.dateTo) search.set(KEYS.dateTo, params.dateTo)
  if (params.page > 1) search.set(KEYS.page, String(params.page))
  if (params.pageSize !== DEFAULT_PAGE_SIZE) search.set(KEYS.pageSize, String(params.pageSize))
  return search
}

export function hasActiveCutFilters(params: CashCutListParams): boolean {
  return (
    params.userId !== '' ||
    params.locationId !== '' ||
    params.dateFrom !== '' ||
    params.dateTo !== ''
  )
}
