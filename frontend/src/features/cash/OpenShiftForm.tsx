import { zodResolver } from '@hookform/resolvers/zod'
import { useEffect } from 'react'
import { useForm } from 'react-hook-form'

import { ApiError } from '../../shared/api'
import { FormField, Select, TextField } from '../../shared/design-system'
import type { OpenShiftInput, ShiftLocation } from './cash-api'
import {
  OPEN_SHIFT_FORM_FIELDS,
  openShiftFormSchema,
  openShiftFormToInput,
  type OpenShiftFormValues,
} from './open-shift-schema'

export interface OpenShiftFormProps {
  formId: string
  locations: readonly ShiftLocation[]
  /** The location chosen when the form opens: the selected one of the top bar. */
  defaultLocationId: number | null
  onSubmit: (input: OpenShiftInput) => void
  /** Error of the last attempt: the messages of the API (422) appear next to their field. */
  serverError?: unknown
}

/** The two fields of «Abrir turno»: the location and the opening float. */
export function OpenShiftForm({
  formId,
  locations,
  defaultLocationId,
  onSubmit,
  serverError,
}: OpenShiftFormProps) {
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors },
  } = useForm<OpenShiftFormValues>({
    resolver: zodResolver(openShiftFormSchema),
    defaultValues: {
      location_id: defaultLocationId === null ? '' : String(defaultLocationId),
      opening_float: '',
    },
    mode: 'onChange',
  })

  useEffect(() => {
    if (!(serverError instanceof ApiError)) return
    for (const field of OPEN_SHIFT_FORM_FIELDS) {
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
          onSubmit(openShiftFormToInput(values))
        })(event)
      }}
    >
      <FormField label="Locación" error={errors.location_id?.message} required>
        <Select
          placeholder="Elige una locación"
          options={locations.map(({ id, name }) => ({ value: String(id), label: name }))}
          {...register('location_id')}
        />
      </FormField>
      <FormField
        label="Fondo inicial (MXN)"
        error={errors.opening_float?.message}
        help="El efectivo con el que empiezas la caja. Puede ser 0."
        required
      >
        <TextField inputMode="decimal" autoComplete="off" {...register('opening_float')} />
      </FormField>
    </form>
  )
}
