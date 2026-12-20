import { useSearchParams } from 'react-router'

import type { CleaningTaskFilters } from './cleaning-api'

/** The location lives in the URL, so a reload (or a link) keeps it. */
export const LOCATION_PARAM = 'locacion'

function parseLocation(value: string | null): number | null {
  const id = Number(value)
  return value !== null && Number.isInteger(id) && id > 0 ? id : null
}

export function useCleaningFilters() {
  const [searchParams, setSearchParams] = useSearchParams()
  const filters: CleaningTaskFilters = {
    locationId: parseLocation(searchParams.get(LOCATION_PARAM)),
  }
  return {
    filters,
    setLocation: (locationId: number | null) => {
      setSearchParams(locationId === null ? {} : { [LOCATION_PARAM]: String(locationId) }, {
        replace: true,
      })
    },
  }
}
