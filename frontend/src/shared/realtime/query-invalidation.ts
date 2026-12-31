import type { QueryClient, QueryKey } from '@tanstack/react-query'

import type { RealtimeEvent, RealtimeEventType } from './events'

/**
 * The query-key prefixes each event makes stale. They are the roots of the key factories of each
 * feature (`reservationQueryKeys.all`, `dailyPanelQueryKeys.all`, `availabilityQueryKeys.all`,
 * `roomsQueryKeys.all`, `roomBoardQueryKeys.all`); `query-invalidation.test.ts` fails if a factory moves away from them.
 */
export const RESERVATIONS_KEY: QueryKey = ['reservations']
export const DAILY_PANEL_KEY: QueryKey = ['daily-panel']
// The availability search AND the calendar of rooms live under this prefix.
export const AVAILABILITY_KEY: QueryKey = ['availability']
export const ROOMS_KEY: QueryKey = ['rooms']
/** The room status board (HU-24): it shows rooms, their guests and their cleaning, so three events refresh it. */
export const ROOM_BOARD_KEY: QueryKey = ['room-board']
/** Housekeeping (HU-26) must build its query keys under this prefix to refresh with its events. */
export const CLEANING_KEY: QueryKey = ['cleaning']

/** The maintenance reports (HU-28): the list and the detail, which also shows the status of the room. */
export const MAINTENANCE_KEY: QueryKey = ['maintenance']

/** The notices of the user (HU-46): the list, the panel and the number of the bell. */
export const NOTIFICATIONS_KEY: QueryKey = ['notifications']

export const QUERY_KEYS_BY_EVENT: Record<RealtimeEventType, readonly QueryKey[]> = {
  'reservation.changed': [RESERVATIONS_KEY, DAILY_PANEL_KEY, AVAILABILITY_KEY, ROOM_BOARD_KEY],
  // A room out of service leaves the availability, and comes back to it (HU-28).
  'room.status_changed': [
    ROOMS_KEY,
    DAILY_PANEL_KEY,
    ROOM_BOARD_KEY,
    AVAILABILITY_KEY,
    MAINTENANCE_KEY,
  ],
  'cleaning_task.changed': [CLEANING_KEY, DAILY_PANEL_KEY, ROOM_BOARD_KEY],
  'maintenance_report.changed': [MAINTENANCE_KEY, ROOM_BOARD_KEY],
  // It only reaches the user the notice is for.
  'notification.created': [NOTIFICATIONS_KEY],
}

/** Marks stale (and refetches, if on screen) what the event changed. */
export function invalidateForEvent(queryClient: QueryClient, event: RealtimeEvent) {
  for (const queryKey of QUERY_KEYS_BY_EVENT[event.type]) {
    void queryClient.invalidateQueries({ queryKey })
  }
}

/** After a gap in the channel events may have been missed: everything on screen is asked again. */
export function invalidateEverything(queryClient: QueryClient) {
  void queryClient.invalidateQueries()
}
