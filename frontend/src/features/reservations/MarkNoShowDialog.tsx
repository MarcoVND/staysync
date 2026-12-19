import { useMutation, useQueryClient } from '@tanstack/react-query'
import { UserX } from 'lucide-react'
import { useState } from 'react'

import { ApiError } from '../../shared/api'
import { Button, Checkbox, Modal, useToast } from '../../shared/design-system'
import { Notice } from '../../shared/standalone'
import {
  markReservationNoShow,
  reservationQueryKeys,
  type ReservationDetail,
} from './reservations-api'
import styles from './ClosingDialog.module.css'

const CONFIRMATION_REQUIRED = 'Marca la casilla para confirmar el No-show'
const GENERIC_ERROR = 'No pudimos marcar el No-show. Inténtalo de nuevo.'

export interface MarkNoShowDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  reservation: ReservationDetail
}

/**
 * «Marcar No-show» (HU-16): the guest did not arrive on the check-in day. Needs an explicit
 * confirmation; the API frees the rooms, keeps the deposit and sends no email.
 */
export function MarkNoShowDialog(props: MarkNoShowDialogProps) {
  // Mounted only while open, so every opening starts from a clean form.
  return props.open ? <MarkNoShowDialogContent {...props} /> : null
}

function MarkNoShowDialogContent({ onOpenChange, reservation }: MarkNoShowDialogProps) {
  const queryClient = useQueryClient()
  const { notify } = useToast()
  const [confirmed, setConfirmed] = useState(false)
  const [confirmationError, setConfirmationError] = useState<string>()
  const [failure, setFailure] = useState<string>()

  const markNoShow = useMutation({
    mutationFn: () => markReservationNoShow(reservation.id),
    onSuccess: async () => {
      onOpenChange(false)
      notify({
        title: `La reservación ${reservation.folio} se marcó como No-show`,
        description: 'Las habitaciones quedaron libres.',
        tone: 'success',
      })
      await queryClient.invalidateQueries({
        queryKey: reservationQueryKeys.all,
      })
    },
    onError: (error) => {
      if (error instanceof ApiError) {
        setFailure(error.message)
        void queryClient.invalidateQueries({
          queryKey: reservationQueryKeys.all,
        })
        return
      }
      setFailure(GENERIC_ERROR)
    },
  })

  function submit() {
    setFailure(undefined)
    if (!confirmed) {
      setConfirmationError(CONFIRMATION_REQUIRED)
      return
    }
    setConfirmationError(undefined)
    markNoShow.mutate()
  }

  return (
    <Modal
      open
      onOpenChange={onOpenChange}
      title="Marcar No-show"
      description={`El huésped ${reservation.guest_name} no llegó el día de entrada de la reservación ${reservation.folio}.`}
      footer={
        <div className={styles.footer}>
          <Button
            variant="ghost"
            onClick={() => {
              onOpenChange(false)
            }}
          >
            Volver
          </Button>
          <Button requiresConnection variant="danger" loading={markNoShow.isPending} onClick={submit}>
            Confirmar No-show
          </Button>
        </div>
      }
    >
      <div className={styles.body}>
        <Notice icon={UserX} tone="warning" role="status">
          Las habitaciones quedarán libres y el anticipo pagado no se borra ni se reembolsa. No se
          envía correo al huésped.
        </Notice>
        <div>
          <Checkbox
            label="Confirmo que el huésped no llegó"
            checked={confirmed}
            onChange={(event) => {
              setConfirmed(event.target.checked)
            }}
          />
          {confirmationError && (
            <p role="alert" className={styles.error}>
              {confirmationError}
            </p>
          )}
        </div>
        {failure && (
          <p role="alert" className={styles.error}>
            {failure}
          </p>
        )}
      </div>
    </Modal>
  )
}
