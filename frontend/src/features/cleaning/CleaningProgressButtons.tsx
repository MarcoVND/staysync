import { Button, useToast } from '../../shared/design-system'
import type { CleaningProgress, CleaningTask } from './cleaning-api'
import { finishedMessage } from './cleaning-labels'
import { useFinishCleaningTask, useStartCleaningTask } from './use-cleaning'

export interface CleaningProgressButtonProps {
  task: CleaningTask
  /** Called with the answer of the API when the action worked (the detail shows its confirmation with it). */
  onDone?: (progress: CleaningProgress) => void
}

/** «Iniciar limpieza»: big and full width, for a task `assigned` to me (HU-27). */
export function StartCleaningButton({ task, onDone }: CleaningProgressButtonProps) {
  const start = useStartCleaningTask()
  return (
    <Button
      size="lg"
      fullWidth
      requiresConnection
      loading={start.isPending}
      aria-label={`Iniciar limpieza de la habitación ${task.room.code}`}
      onClick={() => {
        start.mutate(task.id, { onSuccess: onDone })
      }}
    >
      Iniciar limpieza
    </Button>
  )
}

/**
 * «Terminar»: big and full width, for a task `in_progress`. Without `onDone` it confirms with a toast (the
 * cards); the detail passes its own and shows a confirmation that stays on the screen.
 */
export function FinishCleaningButton({ task, onDone }: CleaningProgressButtonProps) {
  const finish = useFinishCleaningTask()
  const { notify } = useToast()
  return (
    <Button
      size="lg"
      fullWidth
      requiresConnection
      loading={finish.isPending}
      aria-label={`Terminar limpieza de la habitación ${task.room.code}`}
      onClick={() => {
        finish.mutate(task.id, {
          onSuccess: (progress) => {
            if (onDone) {
              onDone(progress)
              return
            }
            const { title, description } = finishedMessage(progress)
            notify({
              title,
              description,
              tone: progress.room_status === 'out_of_service' ? 'warning' : 'success',
            })
          },
        })
      }}
    >
      Terminar
    </Button>
  )
}
