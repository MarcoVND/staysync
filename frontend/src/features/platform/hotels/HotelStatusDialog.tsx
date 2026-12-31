import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { ApiError } from '../../../shared/api'
import { Button, FormField, Modal, Textarea, TextField, useToast } from '../../../shared/design-system'
import { MAX_STATUS_REASON_LENGTH, STATUS_ACTION_COPY } from './hotel-lifecycle'
import {
  changePlatformHotelStatus,
  platformHotelsQueryKeys,
  type HotelStatusAction,
  type PlatformHotelDetail,
} from './hotels-api'
import styles from './PlatformHotels.module.css'

interface HotelStatusDialogProps {
  hotel: PlatformHotelDetail
  /** The action being confirmed; `null` keeps the dialog closed. */
  action: HotelStatusAction | null
  onClose: () => void
}

/** Confirms a status change (HU-40): asks the reason, and to cancel, the hotel's identifier. */
export function HotelStatusDialog({ hotel, action, onClose }: HotelStatusDialogProps) {
  return (
    // Keyed by action so every opening starts empty.
    action && <StatusForm key={action} hotel={hotel} action={action} onClose={onClose} />
  )
}

function StatusForm({
  hotel,
  action,
  onClose,
}: {
  hotel: PlatformHotelDetail
  action: HotelStatusAction
  onClose: () => void
}) {
  const copy = STATUS_ACTION_COPY[action]
  const queryClient = useQueryClient()
  const { notify } = useToast()
  const [reason, setReason] = useState('')
  const [confirmation, setConfirmation] = useState('')
  const [errors, setErrors] = useState<{ reason?: string; confirmation?: string }>({})
  const needsConfirmation = action === 'cancelar'

  const change = useMutation({
    mutationFn: () =>
      changePlatformHotelStatus(hotel.id, action, {
        reason: reason.trim() || null,
        ...(needsConfirmation ? { confirmation: confirmation.trim() } : {}),
      }),
    onSuccess: async (saved) => {
      notify({ title: copy.done, tone: 'success' })
      queryClient.setQueryData(platformHotelsQueryKeys.detail(hotel.id), saved)
      onClose()
      await queryClient.invalidateQueries({ queryKey: platformHotelsQueryKeys.all })
    },
    onError: (error) => {
      if (error instanceof ApiError) {
        const fieldErrors = {
          reason: error.fieldMessage('reason'),
          confirmation: error.fieldMessage('confirmation'),
        }
        if (fieldErrors.reason || fieldErrors.confirmation) {
          setErrors(fieldErrors)
          return
        }
        if (error.status === 409) {
          // Someone else changed the status meanwhile: show the hotel as it is now.
          notify({ title: 'No se pudo cambiar el estado', description: error.message, tone: 'danger' })
          onClose()
          void queryClient.invalidateQueries({ queryKey: platformHotelsQueryKeys.detail(hotel.id) })
          return
        }
      }
      notify({
        title: 'No se pudo cambiar el estado',
        description: 'Revisa tu conexión e inténtalo de nuevo.',
        tone: 'danger',
      })
    },
  })

  function submit() {
    const next: typeof errors = {}
    if (copy.reasonRequired && reason.trim() === '') next.reason = 'Escribe el motivo del cambio'
    if (needsConfirmation && confirmation.trim() !== hotel.slug) {
      next.confirmation = `Escribe «${hotel.slug}» para confirmar`
    }
    setErrors(next)
    if (Object.keys(next).length === 0) change.mutate()
  }

  return (
    <Modal
      open
      onOpenChange={(open) => {
        if (!open && !change.isPending) onClose()
      }}
      title={copy.title}
      description={copy.description}
      footer={
        <>
          <Button variant="secondary" disabled={change.isPending} onClick={onClose}>
            Volver
          </Button>
          <Button
            variant={copy.variant === 'danger' ? 'danger' : 'primary'}
            requiresConnection
            loading={change.isPending}
            onClick={submit}
          >
            {copy.confirmLabel}
          </Button>
        </>
      }
    >
      <form
        noValidate
        className={styles.form}
        onSubmit={(event) => {
          event.preventDefault()
          submit()
        }}
      >
        <FormField
          label="Motivo"
          help={
            copy.reasonRequired
              ? 'Queda en la bitácora de plataforma.'
              : 'Opcional. Queda en la bitácora de plataforma.'
          }
          error={errors.reason}
          required={copy.reasonRequired}
        >
          <Textarea
            maxLength={MAX_STATUS_REASON_LENGTH}
            value={reason}
            onChange={(event) => {
              setReason(event.target.value)
            }}
          />
        </FormField>
        {needsConfirmation && (
          <FormField
            label="Identificador del hotel"
            help={`Escribe «${hotel.slug}» para confirmar.`}
            error={errors.confirmation}
            required
          >
            <TextField
              autoComplete="off"
              spellCheck={false}
              value={confirmation}
              onChange={(event) => {
                setConfirmation(event.target.value)
              }}
            />
          </FormField>
        )}
      </form>
    </Modal>
  )
}
