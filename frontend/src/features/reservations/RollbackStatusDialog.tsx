import { useMutation, useQueryClient } from '@tanstack/react-query'
import { History } from 'lucide-react'
import { useState } from 'react'

import { ApiError } from '../../shared/api'
import {
  Button,
  Checkbox,
  FormField,
  Modal,
  RESERVATION_STATUS_APPEARANCE,
  Textarea,
  useToast,
  type ReservationStatus,
} from '../../shared/design-system'
import { Notice } from '../../shared/standalone'
import { reservationQueryKeys, rollbackReservationStatus } from './reservations-api'
import styles from './RollbackStatusDialog.module.css'

const MAX_REASON_LENGTH = 255
const REASON_REQUIRED = 'Escribe el motivo del regreso de estado'
const CONFIRMATION_REQUIRED = 'Marca la casilla para confirmar el regreso de estado'
const GENERIC_ERROR = 'No pudimos regresar el estado. Inténtalo de nuevo.'

export interface RollbackStatusDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  reservation: { id: number; folio: string; status: ReservationStatus }
  /** The immediate previous status the API says the reservation can go back to. */
  target: ReservationStatus
}

/**
 * «Regresar estado»: only to the immediate previous status, with an explicit confirmation and a
 * mandatory reason; the API saves it in the status history as a rollback and in the audit log (HU-14).
 */
export function RollbackStatusDialog(props: RollbackStatusDialogProps) {
  // Mounted only while open, so every opening starts from a clean form.
  return props.open ? <RollbackStatusDialogContent {...props} /> : null
}

function RollbackStatusDialogContent({
  onOpenChange,
  reservation,
  target,
}: RollbackStatusDialogProps) {
  const queryClient = useQueryClient()
  const { notify } = useToast()
  const [reason, setReason] = useState('')
  const [confirmed, setConfirmed] = useState(false)
  const [reasonError, setReasonError] = useState<string>()
  const [confirmationError, setConfirmationError] = useState<string>()
  const [failure, setFailure] = useState<string>()

  const from = RESERVATION_STATUS_APPEARANCE[reservation.status].label
  const to = RESERVATION_STATUS_APPEARANCE[target].label

  const rollback = useMutation({
    mutationFn: () =>
      rollbackReservationStatus(reservation.id, {
        to_status: target,
        reason: reason.trim(),
        confirmed: true,
      }),
    onSuccess: async () => {
      onOpenChange(false)
      notify({ title: `La reservación volvió a «${to}»`, tone: 'success' })
      await queryClient.invalidateQueries({ queryKey: reservationQueryKeys.all })
    },
    onError: (error) => {
      if (error instanceof ApiError) {
        const fieldMessage = error.fieldMessage('reason')
        if (fieldMessage) {
          setReasonError(fieldMessage)
          return
        }
        setFailure(error.message)
        return
      }
      setFailure(GENERIC_ERROR)
    },
  })

  function submit() {
    const missingReason = reason.trim() === '' ? REASON_REQUIRED : undefined
    const missingConfirmation = confirmed ? undefined : CONFIRMATION_REQUIRED
    setReasonError(missingReason)
    setConfirmationError(missingConfirmation)
    setFailure(undefined)
    if (missingReason || missingConfirmation) return
    rollback.mutate()
  }

  return (
    <Modal
      open
      onOpenChange={onOpenChange}
      title="Regresar estado"
      description={`La reservación ${reservation.folio} regresará de «${from}» a «${to}».`}
      footer={
        <>
          <Button
            variant="ghost"
            onClick={() => {
              onOpenChange(false)
            }}
          >
            Cancelar
          </Button>
          <Button requiresConnection variant="danger" loading={rollback.isPending} onClick={submit}>
            Regresar estado
          </Button>
        </>
      }
    >
      <div className={styles.body}>
        <Notice icon={History} tone="warning" role="status">
          Un regreso de estado se guarda en la bitácora con tu nombre y el motivo. Úsalo solo para
          corregir un error.
        </Notice>
        <FormField label="Motivo" required error={reasonError}>
          <Textarea
            maxLength={MAX_REASON_LENGTH}
            value={reason}
            onChange={(event) => {
              setReason(event.target.value)
            }}
          />
        </FormField>
        <div>
          <Checkbox
            label={`Confirmo que quiero regresar la reservación a «${to}»`}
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
