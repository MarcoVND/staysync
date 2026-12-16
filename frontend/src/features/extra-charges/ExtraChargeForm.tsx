import { zodResolver } from '@hookform/resolvers/zod'
import { useEffect } from 'react'
import { useForm } from 'react-hook-form'

import { ApiError } from '../../shared/api'
import { FormField, TextField } from '../../shared/design-system'
import {
  EXTRA_CHARGE_FORM_FIELDS,
  extraChargeFormSchema,
  extraChargeFormToInput,
  type ExtraChargeFormValues,
} from './extra-charge-form-schema'
import type { ExtraChargeInput } from './extra-charges-api'

export interface ExtraChargeFormProps {
  /** Id of the `<form>`, so the button of the panel footer can submit it. */
  formId: string
  /** The defaults to create a charge; the saved values to edit one. */
  initialValues: ExtraChargeFormValues
  onSubmit: (input: ExtraChargeInput) => void
  /** Error of the last save: the messages of the API (409 and 422) appear next to their field. */
  serverError?: unknown
}

/** The form of a charge of the catalog, for «Nuevo cargo» and «Editar cargo». */
export function ExtraChargeForm({
  formId,
  initialValues,
  onSubmit,
  serverError,
}: ExtraChargeFormProps) {
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors },
  } = useForm<ExtraChargeFormValues>({
    resolver: zodResolver(extraChargeFormSchema),
    defaultValues: initialValues,
    mode: 'onChange',
  })

  useEffect(() => {
    if (!(serverError instanceof ApiError)) return
    for (const field of EXTRA_CHARGE_FORM_FIELDS) {
      const message = serverError.fieldMessage(field)
      if (message) setError(field, { type: 'server', message })
    }
  }, [serverError, setError])

  return (
    <form
      id={formId}
      noValidate
      onSubmit={(event) => {
        void handleSubmit((values) => {
          onSubmit(extraChargeFormToInput(values))
        })(event)
      }}
    >
      <FormField label="Nombre" error={errors.name?.message} required>
        <TextField autoComplete="off" {...register('name')} />
      </FormField>
      <FormField
        label="Monto sugerido (MXN)"
        error={errors.suggested_amount?.message}
        help="Se puede ajustar al aplicar el cargo a una reservación."
        required
      >
        <TextField inputMode="decimal" autoComplete="off" {...register('suggested_amount')} />
      </FormField>
    </form>
  )
}
