import { zodResolver } from '@hookform/resolvers/zod'
import { useEffect } from 'react'
import { useForm, useWatch } from 'react-hook-form'

import { ApiError } from '../../shared/api'
import { FormField, Select, Textarea, TextField, type SelectOption } from '../../shared/design-system'
import {
  ROOM_TYPE_FORM_FIELDS,
  roomTypeFormSchema,
  roomTypeFormToInput,
  type RoomTypeFormValues,
} from './room-type-form-schema'
import { ROOM_CATEGORY_LABELS, type RoomCategory, type RoomTypeInput } from './room-types-api'
import styles from './RoomTypeForm.module.css'

const CATEGORY_OPTIONS: readonly SelectOption[] = (
  Object.keys(ROOM_CATEGORY_LABELS) as RoomCategory[]
).map((category) => ({ value: category, label: ROOM_CATEGORY_LABELS[category] }))

export interface RoomTypeFormProps {
  /** Id of the `<form>`, so the button of the panel footer can submit it. */
  formId: string
  /** The defaults to create a type; the saved values to edit one. */
  initialValues: RoomTypeFormValues
  onSubmit: (input: RoomTypeInput) => void
  /** Error of the last save: the messages of the API (409 and 422) appear next to their field. */
  serverError?: unknown
}

/**
 * The form of a room type, for «Nuevo tipo» and «Editar tipo». It validates while the user types
 * (`mode: 'onChange'`), including «máxima ≥ incluida», with the same rules as the API.
 */
export function RoomTypeForm({ formId, initialValues, onSubmit, serverError }: RoomTypeFormProps) {
  const {
    register,
    handleSubmit,
    control,
    setError,
    trigger,
    getFieldState,
    formState: { errors },
  } = useForm<RoomTypeFormValues>({
    resolver: zodResolver(roomTypeFormSchema),
    defaultValues: initialValues,
    mode: 'onChange',
  })
  const includedCapacity = useWatch({ control, name: 'included_capacity' })

  // «Máxima ≥ incluida» depends on both: changing the included capacity re-checks the maximum,
  // but only once the user has typed it (an empty field must not complain before its turn).
  useEffect(() => {
    const maxState = getFieldState('max_capacity')
    if (maxState.isDirty || maxState.isTouched || initialValues.max_capacity !== '') {
      void trigger('max_capacity')
    }
  }, [includedCapacity, getFieldState, trigger, initialValues.max_capacity])

  useEffect(() => {
    if (!(serverError instanceof ApiError)) return
    for (const field of ROOM_TYPE_FORM_FIELDS) {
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
          onSubmit(roomTypeFormToInput(values))
        })(event)
      }}
    >
      <FormField label="Nombre" error={errors.name?.message} required>
        <TextField autoComplete="off" {...register('name')} />
      </FormField>
      <FormField
        label="Categoría"
        error={errors.category?.message}
        help="Solo cambia la etiqueta que ve el personal; las reglas son las mismas."
        required
      >
        <Select options={CATEGORY_OPTIONS} {...register('category')} />
      </FormField>
      <div className={styles.pair}>
        <FormField label="Capacidad incluida" error={errors.included_capacity?.message} required>
          <TextField inputMode="numeric" autoComplete="off" {...register('included_capacity')} />
        </FormField>
        <FormField label="Capacidad máxima" error={errors.max_capacity?.message} required>
          <TextField inputMode="numeric" autoComplete="off" {...register('max_capacity')} />
        </FormField>
      </div>
      <div className={styles.pair}>
        <FormField
          label="Precio base por noche (MXN)"
          error={errors.base_price?.message}
          required
        >
          <TextField inputMode="decimal" autoComplete="off" {...register('base_price')} />
        </FormField>
        <FormField
          label="Costo por persona extra (MXN)"
          error={errors.extra_person_price?.message}
          help="Por noche, al rebasar la capacidad incluida."
          required
        >
          <TextField inputMode="decimal" autoComplete="off" {...register('extra_person_price')} />
        </FormField>
      </div>
      <FormField label="Descripción" error={errors.description?.message}>
        <Textarea {...register('description')} />
      </FormField>
    </form>
  )
}
