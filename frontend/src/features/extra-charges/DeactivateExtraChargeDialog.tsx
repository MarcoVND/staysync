import { useMutation, useQueryClient } from '@tanstack/react-query'
import { TriangleAlert } from 'lucide-react'

import { ApiError } from '../../shared/api'
import { Button, Modal, useToast } from '../../shared/design-system'
import { Notice } from '../../shared/standalone'
import {
  extraChargesQueryKeys,
  updateExtraCharge,
  type ExtraCharge,
} from './extra-charges-api'

export interface DeactivateExtraChargeDialogProps {
  /** The charge to deactivate; `null` keeps the dialog closed. */
  extraCharge: ExtraCharge | null
  onClose: () => void
}

/** The API refuses with 409 when the charge belongs to the system. */
function blockingReason(error: unknown): string | undefined {
  return error instanceof ApiError && error.status === 409 ? error.message : undefined
}

/**
 * Confirms «Desactivar». There is no delete: this explains why, and shows the API's reason inside
 * the dialog when the charge is one of the system (they can never be deactivated).
 */
export function DeactivateExtraChargeDialog({
  extraCharge,
  onClose,
}: DeactivateExtraChargeDialogProps) {
  const queryClient = useQueryClient()
  const { notify } = useToast()

  const deactivation = useMutation({
    mutationFn: (extraChargeId: number) => updateExtraCharge(extraChargeId, { is_active: false }),
    onSuccess: async () => {
      notify({
        title: 'Cargo extra desactivado',
        description: extraCharge ? `${extraCharge.name} ya no se ofrece al aplicar cargos.` : undefined,
        tone: 'success',
      })
      handleClose()
      await queryClient.invalidateQueries({ queryKey: extraChargesQueryKeys.all })
    },
    onError: (error) => {
      if (blockingReason(error)) return // shown inside the dialog
      notify({
        title: 'No se pudo desactivar el cargo extra',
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
      open={extraCharge !== null}
      onOpenChange={(open) => {
        if (!open) handleClose()
      }}
      title="Desactivar cargo extra"
      description={
        extraCharge ? `¿Desactivar «${extraCharge.name}»? Los cargos no se eliminan.` : undefined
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
              if (extraCharge) deactivation.mutate(extraCharge.id)
            }}
          >
            Desactivar
          </Button>
        </>
      }
    >
      <ul>
        <li>
          No hay opción de eliminar: las reservaciones que ya lo aplicaron conservan el cargo.
        </li>
        <li>Dejará de ofrecerse al aplicar cargos nuevos.</li>
        <li>Los cargos del sistema, como la salida tardía, no se pueden desactivar.</li>
        <li>Puedes reactivarlo cuando quieras.</li>
      </ul>
      {reason && (
        <Notice icon={TriangleAlert} tone="danger">
          {reason}
        </Notice>
      )}
    </Modal>
  )
}
