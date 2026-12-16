import { zodResolver } from '@hookform/resolvers/zod'
import { useEffect } from 'react'
import { useForm, useWatch } from 'react-hook-form'

import { ApiError } from '../../shared/api'
import { FormField, Table, TextField, type TableColumn } from '../../shared/design-system'
import { formatMxn } from '../../shared/format'
import { roomTypeNameWithKind } from '../../shared/room-kind'
import type { RoomTypeSummary } from '../room-types/room-types-api'
import {
  rateFieldName,
  SEASON_FORM_FIELDS,
  seasonFormSchema,
  seasonFormToInput,
  type SeasonFormValues,
} from './season-form-schema'
import type { SeasonInput, SeasonRate } from './seasons-api'
import styles from './SeasonForm.module.css'

export interface SeasonFormProps {
  /** Id of the `<form>`, so the button of the panel footer can submit it. */
  formId: string
  /** The defaults to create a season; the saved values to edit one. */
  initialValues: SeasonFormValues
  /** The active room types: one price field each. Their base price is shown as the reference. */
  roomTypes: readonly RoomTypeSummary[]
  /** Prices of room types that are no longer active: not shown, but saving must not erase them. */
  keptRates: readonly SeasonRate[]
  onSubmit: (input: SeasonInput) => void
  /** Error of the last save: the messages of the API (409 and 422) appear next to their field. */
  serverError?: unknown
}

/**
 * The form of a season, for «Nueva temporada» and «Editar temporada»: name, dates, priority and a
 * table with the price of each room type next to its base price. A blank price uses the base price.
 */
export function SeasonForm({
  formId,
  initialValues,
  roomTypes,
  keptRates,
  onSubmit,
  serverError,
}: SeasonFormProps) {
  const {
    register,
    handleSubmit,
    control,
    setError,
    formState: { errors },
  } = useForm<SeasonFormValues>({
    resolver: zodResolver(seasonFormSchema),
    defaultValues: initialValues,
    mode: 'onChange',
  })
  const startDate = useWatch({ control, name: 'start_date' })

  useEffect(() => {
    if (!(serverError instanceof ApiError)) return
    for (const field of SEASON_FORM_FIELDS) {
      const message = serverError.fieldMessage(field)
      if (message) setError(field, { type: 'server', message })
    }
    for (const roomType of roomTypes) {
      const message = serverError.fieldMessage(`rates.${roomType.id}`)
      if (message) setError(`rates.${rateFieldName(roomType.id)}`, { type: 'server', message })
    }
  }, [serverError, setError, roomTypes])

  const rateColumns: TableColumn<RoomTypeSummary>[] = [
    {
      id: 'type',
      header: 'Tipo',
      cell: (roomType) => <span className={styles.typeName}>{roomTypeNameWithKind(roomType.name, roomType.category)}</span>,
    },
    {
      id: 'base',
      header: 'Precio base',
      align: 'end',
      cell: (roomType) => <span className={styles.basePrice}>{formatMxn(roomType.base_price)}</span>,
    },
    {
      id: 'season',
      header: 'En la temporada',
      cell: (roomType) => {
        const field = rateFieldName(roomType.id)
        const message = errors.rates?.[field]?.message
        return (
          <>
            <TextField
              className={styles.rateInput}
              inputMode="decimal"
              autoComplete="off"
              placeholder="Precio base"
              aria-label={`Precio de ${roomType.name} en la temporada`}
              aria-invalid={message ? true : undefined}
              {...register(`rates.${field}`)}
            />
            {message && (
              <p role="alert" className={styles.rateError}>
                {message}
              </p>
            )}
          </>
        )
      },
    },
  ]

  return (
    <form
      id={formId}
      noValidate
      onSubmit={(event) => {
        void handleSubmit((values) => {
          onSubmit(
            seasonFormToInput(
              values,
              roomTypes.map((roomType) => roomType.id),
              keptRates,
            ),
          )
        })(event)
      }}
    >
      <FormField label="Nombre" error={errors.name?.message} required>
        <TextField autoComplete="off" {...register('name')} />
      </FormField>
      <div className={styles.pair}>
        <FormField label="Fecha inicial" error={errors.start_date?.message} required>
          <TextField type="date" {...register('start_date')} />
        </FormField>
        <FormField
          label="Fecha final"
          error={errors.end_date?.message}
          help="La noche de esta fecha también cuenta."
          required
        >
          <TextField type="date" min={startDate || undefined} {...register('end_date')} />
        </FormField>
      </div>
      <FormField
        label="Prioridad"
        error={errors.priority?.message}
        help="Si dos temporadas se traslapan, se aplica la de mayor prioridad."
        required
      >
        <TextField inputMode="numeric" autoComplete="off" {...register('priority')} />
      </FormField>
      <section className={styles.ratesSection} aria-labelledby={`${formId}-rates`}>
        <h3 id={`${formId}-rates`} className={styles.ratesTitle}>
          Precio por tipo de habitación
        </h3>
        <p className={styles.ratesHelp}>
          Déjalo vacío para que el tipo use su precio base en esta temporada.
        </p>
        {roomTypes.length === 0 ? (
          <p className={styles.ratesHelp}>Aún no hay tipos de habitación activos.</p>
        ) : (
          <Table
            caption="Precio por tipo de habitación en la temporada"
            columns={rateColumns}
            rows={roomTypes}
            getRowId={(roomType) => roomType.id}
          />
        )}
      </section>
    </form>
  )
}
