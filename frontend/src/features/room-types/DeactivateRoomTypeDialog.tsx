import { useMutation, useQueryClient } from '@tanstack/react-query'
import { TriangleAlert } from 'lucide-react'

import { ApiError } from '../../shared/api'
import { Button, Modal, useToast } from '../../shared/design-system'
import { Notice } from '../../shared/standalone'
import { roomTypesQueryKeys, updateRoomType, type RoomTypeSummary } from './room-types-api'

export interface DeactivateRoomTypeDialogProps {
  /** The type to deactivate; `null` keeps the dialog closed. */
  roomType: RoomTypeSummary | null
  onClose: () => void
}

/** The API refuses with 409 while the type has active rooms. */
function blockingReason(error: unknown): string | undefined {
  return error instanceof ApiError && error.status === 409 ? error.message : undefined
}

function activeRoomsText(error: unknown): string | undefined {
  if (!(error instanceof ApiError)) return undefined
  const count = error.details?.active_rooms
  if (typeof count !== 'number') return undefined
  return count === 1 ? 'Tiene 1 habitación activa.' : `Tiene ${count} habitaciones activas.`
}

/**
 * Confirms «Desactivar». There is no delete: this explains why, and shows the API's reason inside
 * the dialog when the type still has active rooms.
 */
export function DeactivateRoomTypeDialog({ roomType, onClose }: DeactivateRoomTypeDialogProps) {
  const queryClient = useQueryClient()
  const { notify } = useToast()

  const deactivation = useMutation({
    mutationFn: (roomTypeId: number) => updateRoomType(roomTypeId, { is_active: false }),
    onSuccess: async () => {
      notify({
        title: 'Tipo de habitación desactivado',
        description: roomType ? `${roomType.name} ya no se ofrece para nuevas habitaciones.` : undefined,
        tone: 'success',
      })
      handleClose()
      await queryClient.invalidateQueries({ queryKey: roomTypesQueryKeys.all })
    },
    onError: (error) => {
      if (blockingReason(error)) return // shown inside the dialog
      notify({
        title: 'No se pudo desactivar el tipo de habitación',
        description: 'Inténtalo de nuevo en unos momentos.',
        tone: 'danger',
      })
    },
  })

  function handleClose() {
    deactivation.reset()
    onClose()
  }

  const reason = blockingReason(deactivation.error)

  return (
    <Modal
      open={roomType !== null}
      onOpenChange={(open) => {
        if (!open) handleClose()
      }}
      title="Desactivar tipo de habitación"
      description={
        roomType ? `¿Desactivar «${roomType.name}»? Los tipos no se eliminan.` : undefined
      }
      footer={
        <>
          <Button variant="secondary" onClick={handleClose}>
            Cancelar
          </Button>
          <Button requiresConnection
            variant="danger"
            loading={deactivation.isPending}
            onClick={() => {
              if (roomType) deactivation.mutate(roomType.id)
            }}
          >
            Desactivar
          </Button>
        </>
      }
    >
      <ul>
        <li>
          No hay opción de eliminar: el tipo conserva sus habitaciones y su historial de
          reservaciones.
        </li>
        <li>Dejará de ofrecerse al registrar habitaciones nuevas.</li>
        <li>Solo se puede desactivar si ya no tiene habitaciones activas.</li>
        <li>Puedes reactivarlo cuando quieras.</li>
      </ul>
      {reason && (
        <Notice icon={TriangleAlert} tone="danger">
          {reason}
          {activeRoomsText(deactivation.error) && <> {activeRoomsText(deactivation.error)}</>}
        </Notice>
      )}
    </Modal>
  )
}
