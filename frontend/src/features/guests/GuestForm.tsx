import { zodResolver } from '@hookform/resolvers/zod'
import { useEffect, useEffectEvent } from 'react'
import { useForm, useWatch } from 'react-hook-form'

import { ApiError } from '../../shared/api'
import { FormField, Textarea, TextField } from '../../shared/design-system'
import {
  formValuesToGuestInput,
  guestFormSchema,
  SERVER_GUEST_FIELDS,
  type GuestFormValues,
} from './guest-form-schema'
import type { GuestInput } from './guests-api'

export const NO_EMAIL_MESSAGE = 'Sin correo: el comprobante se entregará impreso.'

export interface GuestFormProps {
  /** Id of the `<form>`, so a button outside it can submit it. */
  formId: string
  initialValues: GuestFormValues
  onSubmit: (input: GuestInput) => void
  /** Called with every change, so a wizard keeps what was typed even if nobody submits. */
  onValuesChange?: (values: GuestFormValues) => void
  /** Error of the last save: the messages of the API appear next to their field. */
  serverError?: unknown
}

/** The form of a guest: the wizard types a new one here, and the guest page corrects a saved one. */
export function GuestForm({
  formId,
  initialValues,
  onSubmit,
  onValuesChange,
  serverError,
}: GuestFormProps) {
  const {
    register,
    handleSubmit,
    control,
    setError,
    formState: { errors },
  } = useForm<GuestFormValues>({
    resolver: zodResolver(guestFormSchema),
    defaultValues: initialValues,
  })
  const values = useWatch({ control })
  const email = values.email ?? ''
  const notifyChange = useEffectEvent((current: GuestFormValues) => {
    onValuesChange?.(current)
  })

  useEffect(() => {
    notifyChange(values as GuestFormValues)
  }, [values])

  useEffect(() => {
    if (!(serverError instanceof ApiError)) return
    for (const field of SERVER_GUEST_FIELDS) {
      const message = serverError.fieldMessage(field)
      if (message) setError(field, { type: 'server', message })
    }
  }, [serverError, setError])

  return (
    <form
      id={formId}
      noValidate
      onSubmit={(event) => {
        event.stopPropagation()
        void handleSubmit((values) => {
          onSubmit(formValuesToGuestInput(values))
        })(event)
      }}
    >
      <FormField label="Nombre completo" error={errors.full_name?.message} required>
        <TextField autoComplete="off" {...register('full_name')} />
      </FormField>
      <FormField label="Teléfono" error={errors.phone?.message} required>
        <TextField type="tel" inputMode="tel" autoComplete="off" {...register('phone')} />
      </FormField>
      <FormField
        label="Correo electrónico"
        error={errors.email?.message}
        help={email.trim() === '' ? NO_EMAIL_MESSAGE : undefined}
      >
        <TextField
          type="email"
          autoComplete="off"
          inputMode="email"
          autoCapitalize="none"
          spellCheck={false}
          {...register('email')}
        />
      </FormField>
      <FormField label="Procedencia" error={errors.origin?.message}>
        <TextField autoComplete="off" {...register('origin')} />
      </FormField>
      <FormField label="Notas" error={errors.notes?.message}>
        <Textarea rows={3} {...register('notes')} />
      </FormField>
    </form>
  )
}
