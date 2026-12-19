import { useMutation, useQueryClient } from '@tanstack/react-query'
import { TriangleAlert } from 'lucide-react'

import { ApiError } from '../../shared/api'
import { Button, Modal, useToast } from '../../shared/design-system'
import { Notice } from '../../shared/standalone'
import { locationsQueryKeys, updateLocation, type LocationSummary } from './locations-api'

export interface DeactivateLocationDialogProps {
  /** The location to deactivate; `null` keeps the dialog closed. */
  location: LocationSummary | null
  onClose: () => void
}

/** The API refuses with 409 while the location has active rooms or housekeeping staff. */
function blockingReason(error: unknown): string | undefined {
  return error instanceof ApiError && error.status === 409 ? error.message : undefined
}

/**
 * Confirms «Desactivar». There is no delete in StaySync: this explains why, and shows the API's
 * reason inside the dialog when the location cannot be deactivated yet.
 */
export function DeactivateLocationDialog({ location, onClose }: DeactivateLocationDialogProps) {
  const queryClient = useQueryClient()
  const { notify } = useToast()

  const deactivation = useMutation({
    mutationFn: (locationId: number) => updateLocation(locationId, { is_active: false }),
    onSuccess: async () => {
      notify({
        title: 'Locación desactivada',
        description: location ? `${location.name} ya no se ofrece al asignar personal.` : undefined,
        tone: 'success',
      })
      handleClose()
      await queryClient.invalidateQueries({ queryKey: locationsQueryKeys.all })
    },
    onError: (error) => {
      if (blockingReason(error)) return // shown inside the dialog
      notify({
        title: 'No se pudo desactivar la locación',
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
      open={location !== null}
      onOpenChange={(open) => {
        if (!open) handleClose()
      }}
      title="Desactivar locación"
      description={
        location ? `¿Desactivar «${location.name}»? Las locaciones no se eliminan.` : undefined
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
              if (location) deactivation.mutate(location.id)
            }}
          >
            Desactivar
          </Button>
        </>
      }
    >
      <ul>
        <li>
          No hay opción de eliminar: la locación conserva sus habitaciones y reservaciones para no
          perder el historial.
        </li>
        <li>Dejará de ofrecerse al asignar personal de limpieza.</li>
        <li>Puedes reactivarla cuando quieras.</li>
      </ul>
      {reason && (
        <Notice icon={TriangleAlert} tone="danger">
          {reason}
        </Notice>
      )}
    </Modal>
  )
}
