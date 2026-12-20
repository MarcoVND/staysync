import { useSearchParams } from 'react-router'

import { ROOM_STATUSES, type RoomStatus } from '../../shared/design-system'
import type { RoomBoardFilters } from './room-board-api'

/** The filters live in the URL, so the daily panel can link to `/habitaciones?estado=dirty` and a reload keeps them. */
export const STATUS_PARAM = 'estado'
export const LOCATION_PARAM = 'locacion'

/** The path of the board narrowed to one status: where the counters of the daily panel go. */
export function roomBoardPath(status: RoomStatus): string {
  return `/habitaciones?${STATUS_PARAM}=${status}`
}

function parseStatus(value: string | null): RoomStatus | null {
  return ROOM_STATUSES.find((status) => status === value) ?? null
}

function parseLocation(value: string | null): number | null {
  const id = Number(value)
  return value !== null && Number.isInteger(id) && id > 0 ? id : null
}

/** The filters of the URL (a value that is not valid is ignored) and the way to change them. */
export function useRoomBoardFilters() {
  const [searchParams, setSearchParams] = useSearchParams()
  const filters: RoomBoardFilters = {
    locationId: parseLocation(searchParams.get(LOCATION_PARAM)),
    status: parseStatus(searchParams.get(STATUS_PARAM)),
  }

  function update(changes: Partial<RoomBoardFilters>) {
    const next = { ...filters, ...changes }
    const params = new URLSearchParams()
    if (next.status !== null) params.set(STATUS_PARAM, next.status)
    if (next.locationId !== null) params.set(LOCATION_PARAM, String(next.locationId))
    setSearchParams(params, { replace: true })
  }

  return {
    filters,
    hasFilters: filters.locationId !== null || filters.status !== null,
    setLocation: (locationId: number | null) => {
      update({ locationId })
    },
    setStatus: (status: RoomStatus | null) => {
      update({ status })
    },
    clear: () => {
      setSearchParams(new URLSearchParams(), { replace: true })
    },
  }
}
