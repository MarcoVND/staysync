import {
  DateRangePicker,
  FormField,
  Select,
  TextField,
  type DateRange,
  type SelectOption,
} from '../../shared/design-system'
import { MAX_AVAILABILITY_NIGHTS } from './availability-api'
import styles from './AvailabilityPage.module.css'

export interface FilterValues {
  range: DateRange | undefined
  /** What is typed in the field; it can be empty or invalid while the person edits it. */
  guests: string
  locationId: string
  roomTypeId: string
}

export interface AvailabilityFilterBarProps {
  values: FilterValues
  locationOptions: readonly SelectOption[]
  roomTypeOptions: readonly SelectOption[]
  rangeError?: string
  guestsError?: string
  onChange: (changes: Partial<FilterValues>) => void
}

/** Dates, people, location and type: the four filters of the availability screen. */
export function AvailabilityFilterBar({
  values,
  locationOptions,
  roomTypeOptions,
  rangeError,
  guestsError,
  onChange,
}: AvailabilityFilterBarProps) {
  return (
    <form
      className={styles.filters}
      aria-label="Filtros de disponibilidad"
      onSubmit={(event) => {
        event.preventDefault()
      }}
    >
      <div className={styles.dateFilter}>
        <FormField
          label="Llegada y salida"
          help={`Hasta ${String(MAX_AVAILABILITY_NIGHTS)} noches.`}
          error={rangeError}
        >
          <DateRangePicker
            value={values.range}
            onChange={(range) => {
              onChange({ range })
            }}
            aria-label="Llegada y salida"
          />
        </FormField>
      </div>
      <div className={styles.filter}>
        <FormField label="Personas" error={guestsError}>
          <TextField
            type="number"
            inputMode="numeric"
            min={1}
            value={values.guests}
            onChange={(event) => {
              onChange({ guests: event.target.value })
            }}
          />
        </FormField>
      </div>
      <div className={styles.filter}>
        <FormField label="Locación">
          <Select
            options={locationOptions}
            value={values.locationId}
            onChange={(event) => {
              onChange({ locationId: event.target.value })
            }}
          />
        </FormField>
      </div>
      <div className={styles.filter}>
        <FormField label="Tipo de habitación">
          <Select
            options={roomTypeOptions}
            value={values.roomTypeId}
            onChange={(event) => {
              onChange({ roomTypeId: event.target.value })
            }}
          />
        </FormField>
      </div>
    </form>
  )
}
