import { zodResolver } from '@hookform/resolvers/zod'
import { useEffect } from 'react'
import { useForm } from 'react-hook-form'

import { ApiError } from '../../shared/api'
import { FormField, TextField } from '../../shared/design-system'
import { LOCATION_FORM_FIELDS } from './location-form-errors'
import { locationFormSchema, type LocationFormValues } from './location-form-schema'
import type { LocationInput } from './locations-api'

export interface LocationFormProps {
  /** Id of the `<form>`, so the button of the panel footer can submit it. */
  formId: string
  /** Empty to create a location; the saved values to edit one. */
  initialValues: LocationFormValues
  onSubmit: (input: LocationInput) => void
  /** Error of the last save: the messages of the API (409 and 422) appear next to their field. */
  serverError?: unknown
}

/** Name and address of a location, for «Nueva locación» and «Editar locación». */
export function LocationForm({ formId, initialValues, onSubmit, serverError }: LocationFormProps) {
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors },
  } = useForm<LocationFormValues>({
    resolver: zodResolver(locationFormSchema),
    defaultValues: initialValues,
  })

  useEffect(() => {
    if (!(serverError instanceof ApiError)) return
    for (const field of LOCATION_FORM_FIELDS) {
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
          onSubmit({ name: values.name.trim(), address: values.address.trim() })
        })(event)
      }}
    >
      <FormField label="Nombre" error={errors.name?.message} required>
        <TextField autoComplete="off" {...register('name')} />
      </FormField>
      <FormField label="Dirección" error={errors.address?.message} required>
        <TextField autoComplete="off" {...register('address')} />
      </FormField>
    </form>
  )
}
