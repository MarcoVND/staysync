import { Select } from '../../../shared/design-system'
import type { LocationOption } from '../shell-data'

export interface LocationSelectorProps {
  locations: readonly LocationOption[]
  selectedLocationId: number | null
  onSelectLocation: (locationId: number) => void
}

/** Switches the location the screens work on. A hotel with one location has nothing to choose. */
export function LocationSelector({
  locations,
  selectedLocationId,
  onSelectLocation,
}: LocationSelectorProps) {
  if (locations.length <= 1) return null

  return (
    <Select
      aria-label="Locación"
      value={selectedLocationId === null ? '' : String(selectedLocationId)}
      placeholder="Todas las locaciones"
      options={locations.map(({ id, name }) => ({ value: String(id), label: name }))}
      onChange={(event) => {
        onSelectLocation(Number(event.target.value))
      }}
    />
  )
}
