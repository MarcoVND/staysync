import { useQuery } from '@tanstack/react-query'
import { MapPin, MapPinOff, MapPinPlus, Pencil, Power } from 'lucide-react'
import { useState } from 'react'

import {
  Button,
  FormField,
  IconButton,
  PageHeader,
  PageState,
  Select,
  StatusBadge,
  Table,
  type SelectOption,
  type TableColumn,
} from '../../shared/design-system'
import { ConfigBreadcrumb } from '../settings/ConfigBreadcrumb'
import { DeactivateLocationDialog } from './DeactivateLocationDialog'
import { LocationPanel } from './LocationPanel'
import {
  fetchLocationCatalog,
  locationsQueryKeys,
  type LocationSummary,
} from './locations-api'
import { useReactivateLocation } from './use-reactivate-location'
import styles from './LocationsPage.module.css'

type StatusFilter = '' | 'active' | 'inactive'

const STATUS_FILTER_OPTIONS: readonly SelectOption[] = [
  { value: '', label: 'Todas' },
  { value: 'active', label: 'Activas' },
  { value: 'inactive', label: 'Inactivas' },
]

function matchesFilter(location: LocationSummary, filter: StatusFilter): boolean {
  if (filter === 'active') return location.is_active
  if (filter === 'inactive') return !location.is_active
  return true
}

/** `/config/locaciones`: the manager's list of locations: create, edit, deactivate and reactivate. */
export function Component() {
  const [statusFilter, setStatusFilter] = useState<StatusFilter>('')
  const [isPanelOpen, setIsPanelOpen] = useState(false)
  // Kept after the panel closes, so its title does not flip to «Nueva locación» while it slides out.
  const [locationInPanel, setLocationInPanel] = useState<LocationSummary | null>(null)
  const [locationToDeactivate, setLocationToDeactivate] = useState<LocationSummary | null>(null)
  const reactivation = useReactivateLocation()

  const locations = useQuery({
    queryKey: locationsQueryKeys.catalog,
    queryFn: fetchLocationCatalog,
  })

  const isReactivating = (location: LocationSummary) =>
    reactivation.isPending && reactivation.variables === location.id
  const visibleLocations = (locations.data ?? []).filter((location) =>
    matchesFilter(location, statusFilter),
  )

  function openPanel(location: LocationSummary | null) {
    setLocationInPanel(location)
    setIsPanelOpen(true)
  }

  const columns: TableColumn<LocationSummary>[] = [
    {
      id: 'name',
      header: 'Nombre',
      cell: (location) => <span className={styles.name}>{location.name}</span>,
    },
    {
      id: 'address',
      header: 'Dirección',
      cell: (location) => <span className={styles.address}>{location.address}</span>,
    },
    {
      id: 'rooms',
      header: 'Habitaciones activas',
      align: 'end',
      cell: (location) => location.active_rooms_count,
    },
    {
      id: 'status',
      header: 'Estado',
      cell: (location) => (
        <StatusBadge kind="location" status={location.is_active ? 'active' : 'inactive'} />
      ),
    },
    {
      // Icon buttons keep the column narrow enough for 1280 px; each carries its full accessible name.
      id: 'actions',
      header: 'Acciones',
      cell: (location) => (
        <div className={styles.actions}>
          <IconButton
            icon={Pencil}
            label={`Editar ${location.name}`}
            title="Editar"
            onClick={() => {
              openPanel(location)
            }}
          />
          {location.is_active ? (
            <IconButton
              icon={MapPinOff}
              label={`Desactivar ${location.name}`}
              title="Desactivar"
              onClick={() => {
                setLocationToDeactivate(location)
              }}
            />
          ) : (
            <IconButton
              requiresConnection
              icon={Power}
              label={`Reactivar ${location.name}`}
              title="Reactivar"
              disabled={isReactivating(location)}
              aria-busy={isReactivating(location)}
              onClick={() => {
                reactivation.mutate(location.id)
              }}
            />
          )}
        </div>
      ),
    },
  ]

  return (
    <>
      <ConfigBreadcrumb current="Locaciones" />
      <PageHeader
        title="Locaciones"
        description="Las sedes del hotel. Separan habitaciones, personal y reportes."
        actions={
          <Button
            icon={MapPinPlus}
            onClick={() => {
              openPanel(null)
            }}
          >
            Nueva locación
          </Button>
        }
      />
      <div className={styles.filters}>
        <div className={styles.filter}>
          <FormField label="Estado">
            <Select
              options={STATUS_FILTER_OPTIONS}
              value={statusFilter}
              onChange={(event) => {
                setStatusFilter(event.target.value as StatusFilter)
              }}
            />
          </FormField>
        </div>
      </div>
      <PageState
        isLoading={locations.isPending}
        isError={locations.isError}
        onRetry={() => {
          void locations.refetch()
        }}
        isEmpty={visibleLocations.length === 0}
        empty={
          statusFilter === ''
            ? {
                icon: MapPin,
                title: 'Aún no hay locaciones',
                description: 'Crea la primera para poder registrar habitaciones y personal.',
                action: (
                  <Button
                    icon={MapPinPlus}
                    onClick={() => {
                      openPanel(null)
                    }}
                  >
                    Nueva locación
                  </Button>
                ),
              }
            : {
                icon: MapPin,
                title: 'Ninguna locación coincide con el filtro',
                description: 'Cambia el estado para ver las demás.',
              }
        }
      >
        <Table
          caption="Locaciones del hotel"
          columns={columns}
          rows={visibleLocations}
          getRowId={(location) => location.id}
          rowClassName={(location) => (location.is_active ? undefined : styles.inactiveRow)}
        />
      </PageState>
      <LocationPanel
        open={isPanelOpen}
        onOpenChange={setIsPanelOpen}
        location={locationInPanel}
      />
      <DeactivateLocationDialog
        location={locationToDeactivate}
        onClose={() => {
          setLocationToDeactivate(null)
        }}
      />
    </>
  )
}
