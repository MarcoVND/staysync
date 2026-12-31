import { describe, expect, it } from 'vitest'

import { availabilityQueryKeys } from '../../features/availability/availability-api'
import { dailyPanelQueryKeys } from '../../features/home/daily-panel-api'
import { checkOutQueryKeys } from '../../features/reservations/check-out-api'
import { reservationQueryKeys } from '../../features/reservations/reservations-api'
import { cleaningQueryKeys } from '../../features/cleaning/cleaning-api'
import { maintenanceQueryKeys } from '../../features/maintenance/maintenance-api'
import { notificationQueryKeys } from '../../features/notifications/notifications-api'
import { roomBoardQueryKeys } from '../../features/room-board/room-board-api'
import { roomsQueryKeys } from '../../features/rooms/rooms-api'
import {
  AVAILABILITY_KEY,
  CLEANING_KEY,
  DAILY_PANEL_KEY,
  MAINTENANCE_KEY,
  NOTIFICATIONS_KEY,
  QUERY_KEYS_BY_EVENT,
  RESERVATIONS_KEY,
  ROOM_BOARD_KEY,
  ROOMS_KEY,
} from './query-invalidation'
import { REALTIME_EVENT_TYPES } from './events'

describe('query keys of the realtime events', () => {
  it('are the roots of the keys the features really use', () => {
    expect(reservationQueryKeys.all).toEqual(RESERVATIONS_KEY)
    expect(reservationQueryKeys.detail(1).slice(0, 1)).toEqual(RESERVATIONS_KEY)
    expect(checkOutQueryKeys.statement(1).slice(0, 1)).toEqual(RESERVATIONS_KEY)
    expect(dailyPanelQueryKeys.all).toEqual(DAILY_PANEL_KEY)
    expect(availabilityQueryKeys.all).toEqual(AVAILABILITY_KEY)
    expect(roomsQueryKeys.all).toEqual(ROOMS_KEY)
    expect(roomBoardQueryKeys.all).toEqual(ROOM_BOARD_KEY)
    expect(roomBoardQueryKeys.list({ locationId: 1, status: 'dirty' }).slice(0, 1)).toEqual(
      ROOM_BOARD_KEY,
    )
    expect(cleaningQueryKeys.all).toEqual(CLEANING_KEY)
    expect(cleaningQueryKeys.tasks({ locationId: null }).slice(0, 1)).toEqual(CLEANING_KEY)
    expect(cleaningQueryKeys.staff(1).slice(0, 1)).toEqual(CLEANING_KEY)
    expect(cleaningQueryKeys.pending.slice(0, 1)).toEqual(CLEANING_KEY)
    expect(cleaningQueryKeys.mine.slice(0, 1)).toEqual(CLEANING_KEY)
    expect(maintenanceQueryKeys.all).toEqual(MAINTENANCE_KEY)
    expect(maintenanceQueryKeys.detail(1).slice(0, 1)).toEqual(MAINTENANCE_KEY)
    expect(notificationQueryKeys.all).toEqual(NOTIFICATIONS_KEY)
    expect(notificationQueryKeys.list(1, 1, 10).slice(0, 1)).toEqual(NOTIFICATIONS_KEY)
    const filters = {
      checkIn: '2026-01-01',
      checkOut: '2026-01-02',
      guests: 1,
      locationId: '',
      roomTypeId: '',
    }
    expect(availabilityQueryKeys.calendar(filters).slice(0, 1)).toEqual(AVAILABILITY_KEY)
    expect(availabilityQueryKeys.search(filters).slice(0, 1)).toEqual(AVAILABILITY_KEY)
  })

  it('refresh the availability when a room leaves or comes back to the service', () => {
    expect(QUERY_KEYS_BY_EVENT['room.status_changed']).toContainEqual(AVAILABILITY_KEY)
  })

  it('cover every event of the channel', () => {
    expect(Object.keys(QUERY_KEYS_BY_EVENT).sort()).toEqual([...REALTIME_EVENT_TYPES].sort())
  })
})
