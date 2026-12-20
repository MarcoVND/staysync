import { useState } from 'react'

import { Button } from '../../shared/design-system'
import { AssignCleaningDialog } from '../cleaning/AssignCleaningDialog'
import type { BoardCleaningTask, RoomBoardEntry } from './room-board-api'

export interface AssignCleaningActionProps {
  room: RoomBoardEntry
  task: BoardCleaningTask
}

/** «Asignar limpieza» of the side panel: opens the same dialog as `/limpieza`; the board refreshes when it is done. */
export function AssignCleaningAction({ room, task }: AssignCleaningActionProps) {
  const [open, setOpen] = useState(false)
  return (
    <>
      <Button
        variant="secondary"
        aria-haspopup="dialog"
        onClick={() => {
          setOpen(true)
        }}
      >
        Asignar limpieza
      </Button>
      <AssignCleaningDialog
        task={
          open
            ? {
                id: task.id,
                roomCode: room.code,
                locationId: room.location.id,
                locationName: room.location.name,
                assigneeId: task.assignee?.id ?? null,
              }
            : null
        }
        onClose={() => {
          setOpen(false)
        }}
      />
    </>
  )
}
