import { zodResolver } from '@hookform/resolvers/zod'
import { useEffect } from 'react'
import { useForm } from 'react-hook-form'

import { ApiError } from '../../shared/api'
import {
  FormField,
  Select,
  StatusBadge,
  Textarea,
  TextField,
  type RoomStatus,
  type SelectOption,
} from '../../shared/design-system'
import styles from './RoomForm.module.css'
import {
  ROOM_FORM_FIELDS,
  roomFormSchema,
  roomFormToInput,
  type RoomFormValues,
} from './room-form-schema'
import type { RoomInput } from './rooms-api'

export interface RoomFormProps {
  /** Id of the `<form>`, so the button of the panel footer can submit it. */
  formId: string
  /** The defaults to create a room; the saved values to edit one. */
  initialValues: RoomFormValues
  /** The active locations and room types to choose from (plus the room's own, if it is closed). */
  locationOptions: readonly SelectOption[]
  roomTypeOptions: readonly SelectOption[]
  /** Only when editing: the operational status, shown but not editable. */
  status?: RoomStatus
  onSubmit: (input: RoomInput) => void
  /** Error of the last save: the messages of the API (409 and 422) appear next to their field. */
  serverError?: unknown
}

/** The form of a room, for «Nueva habitación» and «Editar habitación». Validates while typing. */
export function RoomForm({
  formId,
  initialValues,
  locationOptions,
  roomTypeOptions,
  status,
  onSubmit,
  serverError,
}: RoomFormProps) {
  const {
    register,
    handleSubmit,
    setError,
    setValue,
    getValues,
    formState: { errors },
  } = useForm<RoomFormValues>({
    resolver: zodResolver(roomFormSchema),
    defaultValues: initialValues,
    mode: 'onChange',
  })

  // The options may arrive after the form: re-apply the value so the select shows the saved one.
  const optionsKey = `${locationOptions.length}-${roomTypeOptions.length}`
  useEffect(() => {
    setValue('location_id', getValues('location_id'))
    setValue('room_type_id', getValues('room_type_id'))
  }, [optionsKey, getValues, setValue])

  useEffect(() => {
    if (!(serverError instanceof ApiError)) return
    for (const field of ROOM_FORM_FIELDS) {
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
          onSubmit(roomFormToInput(values))
        })(event)
      }}
    >
      <FormField
        label="Número o nombre"
        error={errors.code?.message}
        help="No se repite dentro de la misma locación."
        required
      >
        <TextField autoComplete="off" {...register('code')} />
      </FormField>
      <FormField label="Locación" error={errors.location_id?.message} required>
        <Select
          options={locationOptions}
          placeholder="Selecciona una locación"
          disabled={locationOptions.length === 0}
          {...register('location_id')}
        />
      </FormField>
      <FormField label="Tipo de habitación" error={errors.room_type_id?.message} required>
        <Select
          options={roomTypeOptions}
          placeholder="Selecciona un tipo"
          disabled={roomTypeOptions.length === 0}
          {...register('room_type_id')}
        />
      </FormField>
      {status && (
        <div className={styles.status}>
          <span className={styles.statusLabel}>Estado actual</span>
          <StatusBadge kind="room" status={status} />
          <span className={styles.statusHelp}>
            Cambia con el check-in, el check-out, la limpieza y el mantenimiento; no se edita aquí.
          </span>
        </div>
      )}
      <FormField label="Notas" error={errors.notes?.message} help="Solo las ve el personal.">
        <Textarea {...register('notes')} />
      </FormField>
    </form>
  )
}
