import { useMutation, useQueryClient } from '@tanstack/react-query'
import { CalendarClock, CircleAlert } from 'lucide-react'
import { useState } from 'react'

import { ApiError } from '../../shared/api'
import { Button, Checkbox, FormField, Modal, Textarea, useToast } from '../../shared/design-system'
import { formatMxn } from '../../shared/format'
import { Notice } from '../../shared/standalone'
import { cancelReservation, reservationQueryKeys, type ReservationDetail } from './reservations-api'
import styles from './ClosingDialog.module.css'

const MAX_REASON_LENGTH = 255
const CONFIRMATION_REQUIRED = 'Marca la casilla para confirmar la cancelación'
const GENERIC_ERROR = 'No pudimos cancelar la reservación. Inténtalo de nuevo.'

export interface CancelReservationDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  reservation: ReservationDetail
  /** «Mejor reprogramar»: only offered when the reservation can be rescheduled. */
  onReschedule?: () => void
}

/**
 * «Cancelar reservación» (HU-16): warns that the deposit is not refunded and offers to reschedule
 * instead, asks for an explicit confirmation and an optional reason, and says whether the guest is
 * emailed. The API frees the rooms and keeps the payments.
 */
export function CancelReservationDialog(props: CancelReservationDialogProps) {
  // Mounted only while open, so every opening starts from a clean form.
  return props.open ? <CancelReservationDialogContent {...props} /> : null
}

function CancelReservationDialogContent({
  onOpenChange,
  reservation,
  onReschedule,
}: CancelReservationDialogProps) {
  const queryClient = useQueryClient()
  const { notify } = useToast()
  const [reason, setReason] = useState('')
  const [confirmed, setConfirmed] = useState(false)
  const [confirmationError, setConfirmationError] = useState<string>()
  const [reasonError, setReasonError] = useState<string>()
  const [failure, setFailure] = useState<string>()

  const { paid_total: paidTotal, deposit_required: depositRequired } = reservation.account
  const hasPaidDeposit = Number(paidTotal) > 0
  const hasEmail = reservation.guest_email !== null && reservation.guest_email !== ''

  const cancel = useMutation({
    mutationFn: () =>
      cancelReservation(reservation.id, {
        confirmed: true,
        ...(reason.trim() === '' ? {} : { reason: reason.trim() }),
      }),
    onSuccess: async (result) => {
      onOpenChange(false)
      notify({
        title: `La reservación ${reservation.folio} se canceló`,
        description: result.guest_notified
          ? 'Las habitaciones quedaron libres y se avisó al huésped por correo.'
          : 'Las habitaciones quedaron libres. El huésped no tiene correo: avísale por otro medio.',
        tone: 'success',
      })
      await queryClient.invalidateQueries({
        queryKey: reservationQueryKeys.all,
      })
    },
    onError: (error) => {
      if (error instanceof ApiError) {
        const fieldMessage = error.fieldMessage('reason')
        if (fieldMessage) {
          setReasonError(fieldMessage)
          return
        }
        setFailure(error.message)
        // The status changed under us (another user): show the current one.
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
    setReasonError(undefined)
    if (!confirmed) {
      setConfirmationError(CONFIRMATION_REQUIRED)
      return
    }
    setConfirmationError(undefined)
    cancel.mutate()
  }

  return (
    <Modal
      open
      onOpenChange={onOpenChange}
      title="Cancelar reservación"
      description={`Vas a cancelar la reservación ${reservation.folio} de ${reservation.guest_name}.`}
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
          {onReschedule && (
            <Button variant="secondary" icon={CalendarClock} onClick={onReschedule}>
              Mejor reprogramar
            </Button>
          )}
          <Button requiresConnection variant="danger" loading={cancel.isPending} onClick={submit}>
            Confirmar cancelación
          </Button>
        </div>
      }
    >
      <div className={styles.body}>
        <Notice icon={CircleAlert} tone="warning" role="status">
          {hasPaidDeposit
            ? `El anticipo pagado (${formatMxn(paidTotal)}) no se reembolsa.`
            : `El anticipo de esta reservación (${formatMxn(depositRequired)}) no se reembolsa si el huésped ya lo pagó.`}{' '}
          Las habitaciones quedarán libres.
          {onReschedule && ' Si el huésped solo quiere cambiar la fecha, mejor reprograma.'}
        </Notice>
        <FormField label="Motivo (opcional)" error={reasonError}>
          <Textarea
            maxLength={MAX_REASON_LENGTH}
            value={reason}
            onChange={(event) => {
              setReason(event.target.value)
            }}
          />
        </FormField>
        <p>
          {hasEmail
            ? `Se avisará de la cancelación a ${reservation.guest_email ?? ''}.`
            : 'El huésped no tiene correo: avísale por otro medio.'}
        </p>
        <div>
          <Checkbox
            label="Confirmo que quiero cancelar la reservación"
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
