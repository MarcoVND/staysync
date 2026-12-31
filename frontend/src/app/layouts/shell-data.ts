import { createContext, useContext } from 'react'

export interface LocationOption {
  id: number
  name: string
}

/** What the top bar shows of the open shift (the data comes from `useCurrentShift`). */
export interface CashShift {
  openedAt: string
  openingFloat: number | string
}

/**
 * What the top bar needs from modules that do not exist yet. Today it has safe defaults (one hotel
 * location); locations (HU-06) will provide the real values through `ShellDataContext` without
 * touching the layouts.
 */
export interface ShellData {
  locations: readonly LocationOption[]
  selectedLocationId: number | null
  onSelectLocation: (locationId: number) => void
  /** Name of the location of the logged housekeeping user. */
  assignedLocationName: string | null
}

export const DEFAULT_SHELL_DATA: ShellData = {
  locations: [],
  selectedLocationId: null,
  onSelectLocation: () => undefined,
  assignedLocationName: null,
}

export const ShellDataContext = createContext<ShellData>(DEFAULT_SHELL_DATA)

export function useShellData(): ShellData {
  return useContext(ShellDataContext)
}
