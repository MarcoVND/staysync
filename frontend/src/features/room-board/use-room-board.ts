import { useQuery } from '@tanstack/react-query'

import { useFallbackPolling } from '../../shared/realtime'
import { fetchRoomBoard, roomBoardQueryKeys, type RoomBoardFilters } from './room-board-api'

/**
 * The room board under the given filters.
 *
 * The realtime channel (`RealtimeProvider`) invalidates it on `room.status_changed`,
 * `reservation.changed` and `cleaning_task.changed` (the cleaning staff changing a room shows up at
 * once). It only polls (every 30 s) while the channel is down, and it refreshes when the window gets
 * the focus again.
 */
export function useRoomBoard(filters: RoomBoardFilters) {
  const refetchInterval = useFallbackPolling()
  return useQuery({
    queryKey: roomBoardQueryKeys.list(filters),
    queryFn: () => fetchRoomBoard(filters),
    refetchInterval,
    refetchOnWindowFocus: true,
  })
}
