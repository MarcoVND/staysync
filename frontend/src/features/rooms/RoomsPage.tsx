import { useQuery } from '@tanstack/react-query'
import { BedDouble, BedSingle, Pencil, Plus, Power, PowerOff } from 'lucide-react'
import { useState } from 'react'

import {
  Button,
  FormField,
  IconButton,
  PageHeader,
  PageState,
  ROOM_STATUS_APPEARANCE,
  ROOM_STATUSES,
  Select,
  StatusBadge,
  Table,
  type RoomStatus,
  type SelectOption,
  type TableColumn,
} from '../../shared/design-system'
import { fetchLocationCatalog, locationsQueryKeys } from '../locations/locations-api'
import { RoomKindLabel } from '../../shared/room-kind'
import { useFallbackPolling } from '../../shared/realtime'
import { fetchRoomTypeCatalog, roomTypesQueryKeys } from '../room-types/room-types-api'
import { ConfigBreadcrumb } from '../settings/ConfigBreadcrumb'
import { DeactivateRoomDialog } from './DeactivateRoomDialog'
import { RoomPanel } from './RoomPanel'
import { fetchRoomCatalog, roomsQueryKeys, type RoomSummary } from './rooms-api'
import { locationOptionsFor, roomTypeOptionsFor } from './room-options'
import { useReactivateRoom } from './use-reactivate-room'
import styles from './RoomsPage.module.css'

type ActiveFilter = '' | 'active' | 'inactive'

interface RoomFilters {
  locationId: string
  roomTypeId: string
  status: '' | RoomStatus
  active: ActiveFilter
}

const NO_FILTERS: RoomFilters = { locationId: '', roomTypeId: '', status: '', active: '' }

const STATUS_FILTER_OPTIONS: readonly SelectOption[] = [
  { value: '', label: 'Todos' },
  ...ROOM_STATUSES.map((status) => ({ value: status, label: ROOM_STATUS_APPEARANCE[status].label })),
]

const ACTIVE_FILTER_OPTIONS: readonly SelectOption[] = [
  { value: '', label: 'Todas' },
  { value: 'active', label: 'Activas' },
  { value: 'inactive', label: 'Inactivas' },
]

function matchesFilters(room: RoomSummary, filters: RoomFilters): boolean {
  if (filters.locationId !== '' && String(room.location.id) !== filters.locationId) return false
  if (filters.roomTypeId !== '' && String(room.room_type.id) !== filters.roomTypeId) return false
  if (filters.status !== '' && room.status !== filters.status) return false
  if (filters.active === 'active') return room.is_active
  if (filters.active === 'inactive') return !room.is_active
  return true
}

/** `/config/habitaciones`: the manager's list of rooms: create, edit, deactivate and reactivate. */
export function Component() {
  const [filters, setFilters] = useState<RoomFilters>(NO_FILTERS)
  const [isPanelOpen, setIsPanelOpen] = useState(false)
  // Kept after the panel closes, so its title does not flip to «Nueva habitación» while it slides out.
  const [roomInPanel, setRoomInPanel] = useState<RoomSummary | null>(null)
  const [roomToDeactivate, setRoomToDeactivate] = useState<RoomSummary | null>(null)
  const reactivation = useReactivateRoom()

  const refetchInterval = useFallbackPolling()
  const rooms = useQuery({
    queryKey: roomsQueryKeys.catalog,
    queryFn: fetchRoomCatalog,
    refetchInterval,
  })
  // The same catalogs (and cache entries) as the locations and room types screens.
  const locations = useQuery({
    queryKey: locationsQueryKeys.catalog,
    queryFn: fetchLocationCatalog,
  })
  const roomTypes = useQuery({
    queryKey: roomTypesQueryKeys.catalog,
    queryFn: fetchRoomTypeCatalog,
  })

  const hasFilters = Object.values(filters).some((value) => value !== '')
  const visibleRooms = (rooms.data ?? []).filter((room) => matchesFilters(room, filters))
  const isReactivating = (room: RoomSummary) =>
    reactivation.isPending && reactivation.variables === room.id

  function setFilter<Key extends keyof RoomFilters>(key: Key, value: RoomFilters[Key]) {
    setFilters((current) => ({ ...current, [key]: value }))
  }

  function openPanel(room: RoomSummary | null) {
    setRoomInPanel(room)
    setIsPanelOpen(true)
  }

  const filterLocationOptions: SelectOption[] = [
    { value: '', label: 'Todas' },
    ...(locations.data ?? []).map((location) => ({
      value: String(location.id),
      label: location.name,
    })),
  ]
  const filterRoomTypeOptions: SelectOption[] = [
    { value: '', label: 'Todos' },
    ...(roomTypes.data ?? []).map((roomType) => ({
      value: String(roomType.id),
      label: roomType.name,
    })),
  ]

  const columns: TableColumn<RoomSummary>[] = [
    {
      id: 'code',
      header: 'Número o nombre',
      cell: (room) => <span className={styles.code}>{room.code}</span>,
    },
    { id: 'location', header: 'Locación', cell: (room) => room.location.name },
    {
      id: 'type',
      header: 'Tipo',
      cell: (room) => (
        <RoomKindLabel name={room.room_type.name} category={room.room_type.category} />
      ),
    },
    {
      id: 'status',
      header: 'Estado',
      cell: (room) => <StatusBadge kind="room" status={room.status} />,
    },
    {
      id: 'active',
      header: 'Activa',
      cell: (room) => <StatusBadge kind="location" status={room.is_active ? 'active' : 'inactive'} />,
    },
    {
      // Icon buttons keep the column narrow enough for 1280 px; each carries its full accessible name.
      id: 'actions',
      header: 'Acciones',
      cell: (room) => (
        <div className={styles.actions}>
          <IconButton
            icon={Pencil}
            label={`Editar ${room.code} de ${room.location.name}`}
            title="Editar"
            onClick={() => {
              openPanel(room)
            }}
          />
          {room.is_active ? (
            <IconButton
              icon={PowerOff}
              label={`Desactivar ${room.code} de ${room.location.name}`}
              title="Desactivar"
              onClick={() => {
                setRoomToDeactivate(room)
              }}
            />
          ) : (
            <IconButton
              requiresConnection
              icon={Power}
              label={`Reactivar ${room.code} de ${room.location.name}`}
              title="Reactivar"
              disabled={isReactivating(room)}
              aria-busy={isReactivating(room)}
              onClick={() => {
                reactivation.mutate(room.id)
              }}
            />
          )}
        </div>
      ),
    },
  ]

  return (
    <>
      <ConfigBreadcrumb current="Habitaciones" />
      <PageHeader
        title="Habitaciones"
        description="El inventario de cada locación. El estado de una habitación cambia con la operación, no desde aquí."
        actions={
          <Button
            icon={Plus}
            onClick={() => {
              openPanel(null)
            }}
          >
            Nueva habitación
          </Button>
        }
      />
      <div className={styles.filters}>
        <div className={styles.filter}>
          <FormField label="Locación">
            <Select
              options={filterLocationOptions}
              value={filters.locationId}
              onChange={(event) => {
                setFilter('locationId', event.target.value)
              }}
            />
          </FormField>
        </div>
        <div className={styles.filter}>
          <FormField label="Tipo">
            <Select
              options={filterRoomTypeOptions}
              value={filters.roomTypeId}
              onChange={(event) => {
                setFilter('roomTypeId', event.target.value)
              }}
            />
          </FormField>
        </div>
        <div className={styles.filter}>
          <FormField label="Estado">
            <Select
              options={STATUS_FILTER_OPTIONS}
              value={filters.status}
              onChange={(event) => {
                setFilter('status', event.target.value as RoomFilters['status'])
              }}
            />
          </FormField>
        </div>
        <div className={styles.filter}>
          <FormField label="Activa">
            <Select
              options={ACTIVE_FILTER_OPTIONS}
              value={filters.active}
              onChange={(event) => {
                setFilter('active', event.target.value as ActiveFilter)
              }}
            />
          </FormField>
        </div>
      </div>
      <PageState
        isLoading={rooms.isPending}
        isError={rooms.isError}
        onRetry={() => {
          void rooms.refetch()
        }}
        isEmpty={visibleRooms.length === 0}
        empty={
          hasFilters
            ? {
                icon: BedSingle,
                title: 'Ninguna habitación coincide con los filtros',
                description: 'Cambia la locación, el tipo o el estado para ver las demás.',
              }
            : {
                icon: BedDouble,
                title: 'Aún no hay habitaciones',
                description: 'Registra la primera. Necesitas al menos una locación y un tipo activos.',
                action: (
                  <Button
                    icon={Plus}
                    onClick={() => {
                      openPanel(null)
                    }}
                  >
                    Nueva habitación
                  </Button>
                ),
              }
        }
      >
        <Table
          caption="Habitaciones del hotel"
          columns={columns}
          rows={visibleRooms}
          getRowId={(room) => room.id}
          rowClassName={(room) => (room.is_active ? undefined : styles.inactiveRow)}
        />
      </PageState>
      <RoomPanel
        open={isPanelOpen}
        onOpenChange={setIsPanelOpen}
        room={roomInPanel}
        locationOptions={locationOptionsFor(locations.data ?? [], roomInPanel?.location.id)}
        roomTypeOptions={roomTypeOptionsFor(roomTypes.data ?? [], roomInPanel?.room_type.id)}
      />
      <DeactivateRoomDialog
        room={roomToDeactivate}
        onClose={() => {
          setRoomToDeactivate(null)
        }}
      />
    </>
  )
}
