import { useQuery } from '@tanstack/react-query'

import { useFallbackPolling } from '../../shared/realtime'
import { dailyPanelQueryKeys, fetchDailyPanel } from './daily-panel-api'

/**
 * The panel of the day of the selected location (`null`: every location).
 *
 * The realtime channel (`RealtimeProvider`) invalidates it on `reservation.changed` and
 * `room.status_changed`. It only polls (every 30 s) while the channel is down, and it also
 * refreshes each time the window gets the focus again.
 */
export function useDailyPanel(locationId: number | null) {
  const refetchInterval = useFallbackPolling()
  return useQuery({
    queryKey: dailyPanelQueryKeys.forLocation(locationId),
    queryFn: () => fetchDailyPanel(locationId),
    refetchInterval,
    refetchOnWindowFocus: true,
  })
}
