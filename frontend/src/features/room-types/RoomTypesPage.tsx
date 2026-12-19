import { useQuery } from '@tanstack/react-query'
import { LayoutList, PackageMinus, Pencil, Plus, Power } from 'lucide-react'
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
import { formatMxn } from '../../shared/format'
import { roomTypeCategoryLabel } from '../../shared/room-kind'
import { ConfigBreadcrumb } from '../settings/ConfigBreadcrumb'
import { DeactivateRoomTypeDialog } from './DeactivateRoomTypeDialog'
import { RoomTypePanel } from './RoomTypePanel'
import {
  fetchRoomTypeCatalog,
  ROOM_CATEGORY_LABELS,
  roomTypesQueryKeys,
  type RoomCategory,
  type RoomTypeSummary,
} from './room-types-api'
import { capacityLabel } from './room-type-format'
import { useReactivateRoomType } from './use-reactivate-room-type'
import styles from './RoomTypesPage.module.css'

type StatusFilter = '' | 'active' | 'inactive'
type CategoryFilter = '' | RoomCategory

const STATUS_FILTER_OPTIONS: readonly SelectOption[] = [
  { value: '', label: 'Todos' },
  { value: 'active', label: 'Activos' },
  { value: 'inactive', label: 'Inactivos' },
]

const CATEGORY_FILTER_OPTIONS: readonly SelectOption[] = [
  { value: '', label: 'Todas' },
  ...(Object.keys(ROOM_CATEGORY_LABELS) as RoomCategory[]).map((category) => ({
    value: category,
    label: ROOM_CATEGORY_LABELS[category],
  })),
]

function matchesFilters(
  roomType: RoomTypeSummary,
  status: StatusFilter,
  category: CategoryFilter,
): boolean {
  if (category !== '' && roomType.category !== category) return false
  if (status === 'active') return roomType.is_active
  if (status === 'inactive') return !roomType.is_active
  return true
}

/** `/config/tipos`: the manager's list of room types: create, edit, deactivate and reactivate. */
export function Component() {
  const [statusFilter, setStatusFilter] = useState<StatusFilter>('')
  const [categoryFilter, setCategoryFilter] = useState<CategoryFilter>('')
  const [isPanelOpen, setIsPanelOpen] = useState(false)
  // Kept after the panel closes, so its title does not flip to «Nuevo tipo» while it slides out.
  const [typeInPanel, setTypeInPanel] = useState<RoomTypeSummary | null>(null)
  const [typeToDeactivate, setTypeToDeactivate] = useState<RoomTypeSummary | null>(null)
  const reactivation = useReactivateRoomType()

  const roomTypes = useQuery({
    queryKey: roomTypesQueryKeys.catalog,
    queryFn: fetchRoomTypeCatalog,
  })

  const isReactivating = (roomType: RoomTypeSummary) =>
    reactivation.isPending && reactivation.variables === roomType.id
  const visibleTypes = (roomTypes.data ?? []).filter((roomType) =>
    matchesFilters(roomType, statusFilter, categoryFilter),
  )
  const hasFilters = statusFilter !== '' || categoryFilter !== ''

  function openPanel(roomType: RoomTypeSummary | null) {
    setTypeInPanel(roomType)
    setIsPanelOpen(true)
  }

  const columns: TableColumn<RoomTypeSummary>[] = [
    {
      id: 'name',
      header: 'Nombre',
      cell: (roomType) => <span className={styles.name}>{roomType.name}</span>,
    },
    { id: 'category', header: 'Categoría', cell: (roomType) => roomTypeCategoryLabel(roomType.category) },
    {
      id: 'capacity',
      header: 'Capacidad',
      cell: (roomType) => <span className={styles.capacity}>{capacityLabel(roomType)}</span>,
    },
    {
      id: 'basePrice',
      header: 'Precio base',
      align: 'end',
      cell: (roomType) => formatMxn(roomType.base_price),
    },
    {
      id: 'extraPerson',
      header: 'Persona extra',
      align: 'end',
      cell: (roomType) => formatMxn(roomType.extra_person_price),
    },
    { id: 'rooms', header: 'Habitaciones', align: 'end', cell: (roomType) => roomType.rooms_count },
    {
      id: 'status',
      header: 'Estado',
      cell: (roomType) => (
        <StatusBadge kind="room_type" status={roomType.is_active ? 'active' : 'inactive'} />
      ),
    },
    {
      // Icon buttons keep the column narrow enough for 1280 px; each carries its full accessible name.
      id: 'actions',
      header: 'Acciones',
      cell: (roomType) => (
        <div className={styles.actions}>
          <IconButton
            icon={Pencil}
            label={`Editar ${roomType.name}`}
            title="Editar"
            onClick={() => {
              openPanel(roomType)
            }}
          />
          {roomType.is_active ? (
            <IconButton
              icon={PackageMinus}
              label={`Desactivar ${roomType.name}`}
              title="Desactivar"
              onClick={() => {
                setTypeToDeactivate(roomType)
              }}
            />
          ) : (
            <IconButton
              requiresConnection
              icon={Power}
              label={`Reactivar ${roomType.name}`}
              title="Reactivar"
              disabled={isReactivating(roomType)}
              aria-busy={isReactivating(roomType)}
              onClick={() => {
                reactivation.mutate(roomType.id)
              }}
            />
          )}
        </div>
      ),
    },
  ]

  return (
    <>
      <ConfigBreadcrumb current="Tipos de habitación" />
      <PageHeader
        title="Tipos de habitación"
        description="Capacidad, precio base y costo por persona extra de cada tipo. Los departamentos también son tipos."
        actions={
          <Button
            icon={Plus}
            onClick={() => {
              openPanel(null)
            }}
          >
            Nuevo tipo
          </Button>
        }
      />
      <div className={styles.filters}>
        <div className={styles.filter}>
          <FormField label="Categoría">
            <Select
              options={CATEGORY_FILTER_OPTIONS}
              value={categoryFilter}
              onChange={(event) => {
                setCategoryFilter(event.target.value as CategoryFilter)
              }}
            />
          </FormField>
        </div>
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
        isLoading={roomTypes.isPending}
        isError={roomTypes.isError}
        onRetry={() => {
          void roomTypes.refetch()
        }}
        isEmpty={visibleTypes.length === 0}
        empty={
          hasFilters
            ? {
                icon: LayoutList,
                title: 'Ningún tipo coincide con los filtros',
                description: 'Cambia la categoría o el estado para ver los demás.',
              }
            : {
                icon: LayoutList,
                title: 'Aún no hay tipos de habitación',
                description: 'Crea el primero para poder registrar habitaciones.',
                action: (
                  <Button
                    icon={Plus}
                    onClick={() => {
                      openPanel(null)
                    }}
                  >
                    Nuevo tipo
                  </Button>
                ),
              }
        }
      >
        <Table
          caption="Tipos de habitación del hotel"
          columns={columns}
          rows={visibleTypes}
          getRowId={(roomType) => roomType.id}
          rowClassName={(roomType) => (roomType.is_active ? undefined : styles.inactiveRow)}
        />
      </PageState>
      <RoomTypePanel open={isPanelOpen} onOpenChange={setIsPanelOpen} roomType={typeInPanel} />
      <DeactivateRoomTypeDialog
        roomType={typeToDeactivate}
        onClose={() => {
          setTypeToDeactivate(null)
        }}
      />
    </>
  )
}
