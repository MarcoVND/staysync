import { useMutation, useQueryClient } from '@tanstack/react-query'

import { Button, Modal, useToast } from '../../shared/design-system'
import { HoldingReservationsNotice } from './HoldingReservationsNotice'
import { holdingReservationsOf } from './room-form-errors'
import { roomsQueryKeys, updateRoom, type RoomSummary } from './rooms-api'

export interface DeactivateRoomDialogProps {
  /** The room to deactivate; `null` keeps the dialog closed. */
  room: RoomSummary | null
  onClose: () => void
}

/**
 * Confirms «Desactivar». There is no delete: this explains why, and when the API refuses with its
 * 409 (future active reservations) it lists their folios as links inside the dialog.
 */
export function DeactivateRoomDialog({ room, onClose }: DeactivateRoomDialogProps) {
  const queryClient = useQueryClient()
  const { notify } = useToast()

  const deactivation = useMutation({
    mutationFn: (roomId: number) => updateRoom(roomId, { is_active: false }),
    onSuccess: async () => {
      notify({
        title: 'Habitación desactivada',
        description: room ? `${room.code} ya no aparece en la disponibilidad.` : undefined,
        tone: 'success',
      })
      handleClose()
      await queryClient.invalidateQueries({ queryKey: roomsQueryKeys.all })
    },
    onError: (error) => {
      if (holdingReservationsOf(error)) return // shown inside the dialog
      notify({
        title: 'No se pudo desactivar la habitación',
        description: 'Inténtalo de nuevo en unos momentos.',
        tone: 'danger',
      })
    },
  })

  function handleClose() {
    deactivation.reset()
    onClose()
  }

  return (
    <Modal
      open={room !== null}
      onOpenChange={(open) => {
        if (!open) handleClose()
      }}
      title="Desactivar habitación"
      description={room ? `¿Desactivar la habitación «${room.code}» de ${room.location.name}?` : undefined}
      footer={
        <>
          <Button variant="secondary" onClick={handleClose}>
            Cancelar
          </Button>
          <Button requiresConnection
            variant="danger"
            loading={deactivation.isPending}
            onClick={() => {
              if (room) deactivation.mutate(room.id)
            }}
          >
            Desactivar
          </Button>
        </>
      }
    >
      <ul>
        <li>
          No hay opción de eliminar: la habitación conserva su historial de reservaciones.
        </li>
        <li>Dejará de aparecer en la disponibilidad y en las reservaciones nuevas.</li>
        <li>
          Solo se puede desactivar si no tiene reservaciones futuras activas (pendientes de anticipo,
          confirmadas o en estancia).
        </li>
        <li>Puedes reactivarla cuando quieras.</li>
      </ul>
      <HoldingReservationsNotice error={deactivation.error} />
    </Modal>
  )
}
