import { zodResolver } from '@hookform/resolvers/zod'
import { useEffect } from 'react'
import { Controller, useForm } from 'react-hook-form'

import { ApiError } from '../../shared/api'
import { Button, FormField, Select, TextField, type SelectOption } from '../../shared/design-system'
import { VALIDITY_UNIT_LABELS, type PoliciesInput, type ValidityUnit } from './policies-api'
import {
  POLICIES_FORM_FIELDS,
  policiesFormSchema,
  policiesFormToInput,
  type PoliciesFormValues,
} from './policies-form-schema'
import { TimeZonePicker } from './TimeZonePicker'
import styles from './PoliciesPage.module.css'

const UNIT_OPTIONS: readonly SelectOption[] = (Object.keys(VALIDITY_UNIT_LABELS) as ValidityUnit[]).map(
  (unit) => ({ value: unit, label: VALIDITY_UNIT_LABELS[unit] }),
)

export interface PoliciesFormProps {
  initialValues: PoliciesFormValues
  onSubmit: (input: PoliciesInput) => void
  isSaving: boolean
  /** Error of the last save: the messages of the API (422) appear next to their field. */
  serverError?: unknown
}

/** The form of the policies of the hotel. It validates while the user types, with the same rules as the API. */
export function PoliciesForm({ initialValues, onSubmit, isSaving, serverError }: PoliciesFormProps) {
  const {
    register,
    control,
    handleSubmit,
    setError,
    formState: { errors },
  } = useForm<PoliciesFormValues>({
    resolver: zodResolver(policiesFormSchema),
    defaultValues: initialValues,
    mode: 'onChange',
  })

  useEffect(() => {
    if (!(serverError instanceof ApiError)) return
    for (const field of POLICIES_FORM_FIELDS) {
      const message = serverError.fieldMessage(field)
      if (message) setError(field, { type: 'server', message })
    }
  }, [serverError, setError])

  return (
    <form
      className={styles.form}
      noValidate
      onSubmit={(event) => {
        void handleSubmit((values) => {
          onSubmit(policiesFormToInput(values))
        })(event)
      }}
    >
      <FormField
        label="Anticipo (%)"
        error={errors.deposit_percentage?.message}
        help="Porcentaje del total que se pide para confirmar. De 0 a 100."
        required
      >
        <TextField inputMode="decimal" autoComplete="off" {...register('deposit_percentage')} />
      </FormField>
      <FormField
        label="Tiempo de apartado sin anticipo (horas)"
        error={errors.hold_hours?.message}
        help="Pasado este tiempo, la reservación sin anticipo vence."
        required
      >
        <TextField inputMode="numeric" autoComplete="off" {...register('hold_hours')} />
      </FormField>
      <div className={styles.pair}>
        <FormField
          label="Vigencia del anticipo para reprogramar"
          error={errors.reschedule_validity_value?.message}
          required
        >
          <TextField
            inputMode="numeric"
            autoComplete="off"
            {...register('reschedule_validity_value')}
          />
        </FormField>
        <FormField label="Unidad de la vigencia" error={errors.reschedule_validity_unit?.message} required>
          <Select options={UNIT_OPTIONS} {...register('reschedule_validity_unit')} />
        </FormField>
      </div>
      <div className={styles.pair}>
        <FormField label="Hora de check-in" error={errors.check_in_time?.message} required>
          <TextField type="time" {...register('check_in_time')} />
        </FormField>
        <FormField
          label="Hora de check-out"
          error={errors.check_out_time?.message}
          help="Base para sugerir la salida tardía."
          required
        >
          <TextField type="time" {...register('check_out_time')} />
        </FormField>
      </div>
      <Controller
        control={control}
        name="timezone"
        render={({ field }) => (
          <TimeZonePicker
            value={field.value}
            onChange={field.onChange}
            error={errors.timezone?.message}
          />
        )}
      />
      <div className={styles.actions}>
        <Button type="submit" loading={isSaving}>
          Guardar políticas
        </Button>
      </div>
    </form>
  )
}
