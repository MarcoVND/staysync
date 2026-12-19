import { zodResolver } from '@hookform/resolvers/zod'
import { useEffect } from 'react'
import { useForm, useWatch } from 'react-hook-form'

import { ApiError } from '../../shared/api'
import { Button, FormField, Textarea, TextField } from '../../shared/design-system'
import { formatMxn } from '../../shared/format'
import type { CloseShiftInput } from './cash-api'
import { cashDifference } from './cash-difference'
import {
  CLOSE_SHIFT_FORM_FIELDS,
  closeShiftFormSchema,
  closeShiftFormToInput,
  type CloseShiftFormValues,
} from './close-shift-schema'
import { DifferenceText } from './DifferenceText'
import styles from './CloseShiftForm.module.css'

export interface CloseShiftFormProps {
  /** What the drawer should hold (`expected_cash`): the difference is computed against it as the user types. */
  expectedCash: string
  onSubmit: (input: CloseShiftInput) => void
  /** Error of the last attempt: the messages of the API (422) appear next to their field. */
  serverError?: unknown
}

/** Asks for the counted cash and shows the difference with the expected cash while the user types. */
export function CloseShiftForm({ expectedCash, onSubmit, serverError }: CloseShiftFormProps) {
  const {
    register,
    handleSubmit,
    setError,
    control,
    formState: { errors },
  } = useForm<CloseShiftFormValues>({
    resolver: zodResolver(closeShiftFormSchema),
    defaultValues: { counted_cash: '', notes: '' },
    mode: 'onChange',
  })

  useEffect(() => {
    if (!(serverError instanceof ApiError)) return
    for (const field of CLOSE_SHIFT_FORM_FIELDS) {
      const message = serverError.fieldMessage(field)
      if (message) setError(field, { type: 'server', message })
    }
  }, [serverError, setError])

  const counted = useWatch({ control, name: 'counted_cash' })
  const difference = cashDifference(counted, expectedCash)

  return (
    <form
      className={styles.form}
      noValidate
      aria-label="Corte de caja"
      onSubmit={(event) => {
        void handleSubmit((values) => {
          onSubmit(closeShiftFormToInput(values))
        })(event)
      }}
    >
      <FormField
        label="Efectivo contado (MXN)"
        error={errors.counted_cash?.message}
        help={`Cuenta el efectivo del cajón. Se esperan ${formatMxn(expectedCash)}.`}
        required
      >
        <TextField inputMode="decimal" autoComplete="off" {...register('counted_cash')} />
      </FormField>
      <p className={styles.difference} role="status" aria-live="polite">
        {difference === null ? (
          'Escribe el efectivo contado para ver la diferencia.'
        ) : (
          <>
            Diferencia: <DifferenceText difference={difference} />
          </>
        )}
      </p>
      <FormField label="Observaciones" error={errors.notes?.message}>
        <Textarea {...register('notes')} />
      </FormField>
      <Button type="submit">Cerrar turno</Button>
    </form>
  )
}
