import { useMutation, useQueryClient } from '@tanstack/react-query'
import { TriangleAlert } from 'lucide-react'
import { useState } from 'react'

import { ApiError } from '../../shared/api'
import { Button, Modal, Spinner, useToast } from '../../shared/design-system'
import { ROOM_BOARD_KEY } from '../../shared/realtime/query-invalidation'
import { Notice } from '../../shared/standalone'
import { assignCleaningTask, cleaningQueryKeys, type CleaningStaffMember } from './cleaning-api'
import { useCleaningStaff } from './use-cleaning'
import styles from './Cleaning.module.css'

/** What the dialog needs to know about the task: the room, where it is and who has it now. */
export interface AssignableTask {
  id: number
  roomCode: string
  locationId: number
  locationName: string
  /** The employee who has it now (reassigning); `null` when it is still pending. */
  assigneeId: number | null
}

export interface AssignCleaningDialogProps {
  /** The task to give; `null` keeps the dialog closed. */
  task: AssignableTask | null
  onClose: () => void
}

function openTasksText(openTasks: number): string {
  if (openTasks === 0) return 'Sin tareas abiertas'
  return openTasks === 1 ? '1 tarea abierta' : `${String(openTasks)} tareas abiertas`
}

/** 422 (the employee cannot clean it) and 409 (the task already started or ended) say why, in Spanish. */
function refusalOf(error: unknown): string | undefined {
  if (!(error instanceof ApiError)) return undefined
  if (error.status === 422) return error.fieldMessage('user_id') ?? error.message
  if (error.status === 409) return error.message
  return undefined
}

function StaffChoices({
  staff,
  selectedId,
  currentId,
  onSelect,
}: {
  staff: readonly CleaningStaffMember[]
  selectedId: number | null
  currentId: number | null
  onSelect: (userId: number) => void
}) {
  return (
    <fieldset className={styles.staff}>
      <legend className={styles.staffLegend}>Personal de limpieza de la locación</legend>
      {staff.map((member) => {
        const isCurrent = member.id === currentId
        return (
          <label key={member.id} className={styles.staffOption}>
            <input
              type="radio"
              name="cleaning-assignee"
              value={member.id}
              checked={selectedId === member.id}
              disabled={isCurrent}
              onChange={() => {
                onSelect(member.id)
              }}
            />
            <span className={styles.staffName}>{member.full_name}</span>
            <span className={styles.staffLoad}>
              {isCurrent ? 'Ya tiene esta tarea' : openTasksText(member.open_tasks)}
            </span>
          </label>
        )
      })}
    </fieldset>
  )
}

/**
 * Gives a cleaning task to an employee (HU-25), or reassigns it. It offers only the active housekeeping staff of the
 * room's location with the tasks each one has open, and shows the API's reason inside the dialog when it refuses
 * (the employee cannot clean it: 422; the task already started or ended: 409). The same dialog serves `/limpieza`
 * and the action of the room board.
 */
export function AssignCleaningDialog({ task, onClose }: AssignCleaningDialogProps) {
  const queryClient = useQueryClient()
  const { notify } = useToast()
  const [selectedId, setSelectedId] = useState<number | null>(null)
  const staff = useCleaningStaff(task?.locationId ?? null, task !== null)

  const refresh = () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: cleaningQueryKeys.all }),
      queryClient.invalidateQueries({ queryKey: ROOM_BOARD_KEY }),
    ])

  const assignment = useMutation({
    mutationFn: (userId: number) => {
      if (!task) throw new Error('There is no task to assign.')
      return assignCleaningTask(task.id, userId)
    },
    onSuccess: async (assigned) => {
      notify({
        title: 'Tarea asignada',
        description: `${assigned.assignee?.full_name ?? 'El empleado'} limpiará la habitación ${assigned.room.code}.`,
        tone: 'success',
      })
      handleClose()
      await refresh()
    },
    onError: async (error) => {
      // The task changed under our feet (409) or the employee did (422): show the reason and the fresh data.
      if (refusalOf(error)) {
        await refresh()
        return
      }
      notify({
        title: 'No se pudo asignar la tarea',
        description: 'Inténtalo de nuevo en unos momentos.',
        tone: 'danger',
      })
    },
  })

  function handleClose() {
    assignment.reset()
    setSelectedId(null)
    onClose()
  }

  const reason = refusalOf(assignment.error)
  const isReassignment = task?.assigneeId != null
  const members = staff.data ?? []

  return (
    <Modal
      open={task !== null}
      onOpenChange={(open) => {
        if (!open) handleClose()
      }}
      title={isReassignment ? 'Reasignar limpieza' : 'Asignar limpieza'}
      description={task ? `Habitación ${task.roomCode} · ${task.locationName}` : undefined}
      footer={
        <>
          <Button variant="secondary" onClick={handleClose}>
            Cancelar
          </Button>
          <Button
            requiresConnection
            loading={assignment.isPending}
            disabled={selectedId === null}
            onClick={() => {
              if (selectedId !== null) assignment.mutate(selectedId)
            }}
          >
            {isReassignment ? 'Reasignar' : 'Asignar'}
          </Button>
        </>
      }
    >
      <div className={styles.dialogBody}>
        {staff.isPending && task !== null ? (
          <p role="status" className={styles.muted}>
            <Spinner /> Cargando personal…
          </p>
        ) : staff.isError ? (
          <Notice icon={TriangleAlert} tone="danger">
            No pudimos cargar el personal de limpieza. Inténtalo de nuevo.
          </Notice>
        ) : members.length === 0 ? (
          <p className={styles.muted}>
            No hay personal de limpieza activo en esta locación. Pide al gerente que lo registre.
          </p>
        ) : (
          <StaffChoices
            staff={members}
            selectedId={selectedId}
            currentId={task?.assigneeId ?? null}
            onSelect={setSelectedId}
          />
        )}
        {reason && (
          <Notice icon={TriangleAlert} tone="danger">
            {reason}
          </Notice>
        )}
      </div>
    </Modal>
  )
}
