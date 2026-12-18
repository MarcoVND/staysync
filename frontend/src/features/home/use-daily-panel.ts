import { useQuery } from '@tanstack/react-query'

import { dailyPanelQueryKeys, fetchDailyPanel } from './daily-panel-api'

/** How often the panel asks the API again while it is on screen. */
export const DAILY_PANEL_REFETCH_INTERVAL_MS = 30_000

/**
 * The panel of the day of the selected location (`null`: every location).
 *
 * Today it stays fresh by polling: every 30 s and each time the window gets the focus again.
 * EXTENSION POINT (TEC-13, real time): when the realtime channel exists, subscribe here to the
 * events `reservation.changed` and `room.status_changed` and call
 * `queryClient.invalidateQueries({ queryKey: dailyPanelQueryKeys.all })` on each one. Then lower
 * the polling to a safety net (or remove `refetchInterval`); nothing outside this hook changes.
 */
export function useDailyPanel(locationId: number | null) {
  return useQuery({
    queryKey: dailyPanelQueryKeys.forLocation(locationId),
    queryFn: () => fetchDailyPanel(locationId),
    refetchInterval: DAILY_PANEL_REFETCH_INTERVAL_MS,
    refetchOnWindowFocus: true,
  })
}
