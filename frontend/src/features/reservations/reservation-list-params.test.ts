import { describe, expect, it } from 'vitest'

import { DEFAULT_PAGE_SIZE, hasActiveFilters, paramsFromSearch, searchFromParams } from './reservation-list-params'

describe('the list filters in the URL', () => {
  it('reads statuses, dates, location, search and page, ignoring what is not valid', () => {
    const params = paramsFromSearch(
      new URLSearchParams(
        'estado=confirmed&estado=in_house&estado=inventado&desde=2026-03-01&hasta=2026-03-31&locacion=4&q=jose&pagina=3&por-pagina=25',
      ),
    )

    expect(params).toEqual({
      statuses: ['confirmed', 'in_house'],
      dateFrom: '2026-03-01',
      dateTo: '2026-03-31',
      locationId: '4',
      q: 'jose',
      page: 3,
      pageSize: 25,
    })
  })

  it('falls back to the defaults for an empty or broken query', () => {
    const params = paramsFromSearch(new URLSearchParams('pagina=-2&por-pagina=7'))

    expect(params).toMatchObject({ statuses: [], q: '', page: 1, pageSize: DEFAULT_PAGE_SIZE })
    expect(hasActiveFilters(params)).toBe(false)
  })

  it('writes only what differs from the default, and round trips', () => {
    const params = {
      statuses: ['cancelled' as const],
      dateFrom: '',
      dateTo: '',
      locationId: '2',
      q: '',
      page: 1,
      pageSize: DEFAULT_PAGE_SIZE,
    }

    const search = searchFromParams(params)

    expect(search.toString()).toBe('estado=cancelled&locacion=2')
    expect(paramsFromSearch(search)).toEqual(params)
    expect(searchFromParams({ ...params, statuses: [], locationId: '' }).toString()).toBe('')
    expect(hasActiveFilters(params)).toBe(true)
  })
})
