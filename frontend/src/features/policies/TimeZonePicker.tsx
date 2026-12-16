import { useState } from 'react'

import { FormField, Select, TextField } from '../../shared/design-system'
import { searchTimeZones, timeZoneOptions } from './time-zones'

export interface TimeZonePickerProps {
  value: string
  onChange: (timeZone: string) => void
  error?: string
}

/**
 * Chooses the time zone of the hotel: a search box that narrows the list by name or IANA id, and the
 * list itself, with the zones of Mexico first. The chosen zone never leaves the list.
 */
export function TimeZonePicker({ value, onChange, error }: TimeZonePickerProps) {
  const [query, setQuery] = useState('')
  const all = timeZoneOptions(undefined, value)
  const matching = searchTimeZones(all, query, value)
  const matchCount = matching.length - (matching.some((option) => option.id === value) ? 1 : 0)

  return (
    <>
      <FormField label="Buscar zona horaria" help="Escribe una ciudad, estado o zona, por ejemplo «Cancún».">
        <TextField
          type="search"
          autoComplete="off"
          value={query}
          onChange={(event) => {
            setQuery(event.target.value)
          }}
        />
      </FormField>
      <FormField
        label="Zona horaria"
        error={error}
        help={
          query.trim() === ''
            ? 'Los vencimientos del apartado, los recordatorios y los horarios usan esta zona. Las de México van primero.'
            : `${matchCount} ${matchCount === 1 ? 'zona coincide' : 'zonas coinciden'} con la búsqueda.`
        }
        required
      >
        <Select
          options={matching.map((option) => ({ value: option.id, label: option.label }))}
          value={value}
          onChange={(event) => {
            onChange(event.target.value)
          }}
        />
      </FormField>
    </>
  )
}
