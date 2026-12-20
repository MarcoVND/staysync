import type { ReactNode } from 'react'

import { ButtonLink } from '../../shared/design-system'
import { canAssign } from '../cleaning/cleaning-labels'
import { detailPath } from '../reservations/reservation-paths'
import type { HotelModule } from '../../shared/auth'
import { AssignCleaningAction } from './AssignCleaningAction'
import type { RoomBoardEntry } from './room-board-api'

/** What an action of the side panel needs to decide whether it applies and how it looks. */
export interface RoomActionContext {
  room: RoomBoardEntry
  /** Whether the signed-in role can use a module (`can(module)` of `useCan`). */
  can: (module: HotelModule) => boolean
}

/**
 * An action of the side panel of a room. `render` returns what to show, or `null` when the action
 * does not apply to this room or this role: the panel never shows a button that cannot do anything.
 */
export interface RoomAction {
  id: string
  render: (context: RoomActionContext) => ReactNode
}

/** The reservation the panel talks about: the one in the room, or else the next to arrive. */
export function reservationIdOf(room: RoomBoardEntry): number | null {
  return room.current_guest?.reservation_id ?? room.next_arrival?.reservation_id ?? null
}

const VIEW_RESERVATION: RoomAction = {
  id: 'view-reservation',
  render: ({ room, can }) => {
    const reservationId = reservationIdOf(room)
    if (reservationId === null || !can('reservations')) return null
    return (
      <ButtonLink to={detailPath(reservationId)} variant="secondary">
        Ver reservación
      </ButtonLink>
    )
  },
}

// Giving the cleaning of the room to somebody (HU-25): only with an open task that can still be assigned.
const ASSIGN_CLEANING: RoomAction = {
  id: 'assign-cleaning',
  render: ({ room, can }) => {
    const task = room.cleaning_task
    if (task === null || !can('front_desk') || !canAssign(task.status)) return null
    return <AssignCleaningAction room={room} task={task} />
  },
}

/** The actions of the side panel, in order. To add one, add a `RoomAction` here: the panel and its tests do not change. */
export const ROOM_ACTIONS: readonly RoomAction[] = [VIEW_RESERVATION, ASSIGN_CLEANING]
