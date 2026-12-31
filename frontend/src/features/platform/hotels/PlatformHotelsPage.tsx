import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Building2, Plus } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'

import { panelCan, panelSessionStore, useSession } from '../../../shared/auth'
import {
  ButtonLink,
  FormField,
  PageHeader,
  PageState,
  Select,
  StatusBadge,
  Table,
  TextField,
  type HotelStatus,
  type TableColumn,
} from '../../../shared/design-system'
import { formatDate } from '../../../shared/format'
import { useDebouncedValue } from '../../../shared/hooks/use-debounced-value'
import { contactText, HOTEL_STATUS_FILTER_OPTIONS, PANEL_TIME_ZONE } from './hotel-format'
import {
  fetchPlatformHotels,
  platformHotelsQueryKeys,
  type HotelListParams,
  type PlatformHotel,
} from './hotels-api'
import styles from './PlatformHotels.module.css'

const PAGE_SIZE_OPTIONS = [20, 50, 100] as const
const SEARCH_DELAY_MS = 300

const COLUMNS: TableColumn<PlatformHotel>[] = [
  {
    id: 'name',
    header: 'Hotel',
    cell: (hotel) => (
      <Link to={`/admin/hoteles/${hotel.id}`} className={styles.nameLink}>
        {hotel.name}
      </Link>
    ),
  },
  {
    id: 'slug',
    header: 'Identificador',
    cell: (hotel) => <code className={styles.slug}>{hotel.slug}</code>,
  },
  {
    id: 'status',
    header: 'Estado',
    cell: (hotel) => <StatusBadge kind="hotel" status={hotel.status} />,
  },
  {
    id: 'createdAt',
    header: 'Alta',
    cell: (hotel) => formatDate(hotel.created_at, PANEL_TIME_ZONE),
  },
  {
    id: 'contact',
    header: 'Contacto',
    cell: (hotel) => <span className={styles.contact}>{contactText(hotel)}</span>,
  },
]

/** `/admin/hoteles`: the client hotels of StaySync, searched by name or identifier and filtered by status. */
export function Component() {
  const session = useSession(panelSessionStore)
  const canCreate = session !== null && panelCan(session.user.role, 'hotel_lifecycle')
  const [text, setText] = useState('')
  const search = useDebouncedValue(text.trim(), SEARCH_DELAY_MS)
  const [status, setStatus] = useState<HotelStatus | ''>('')
  const [paging, setPaging] = useState({
    page: 1,
    pageSize: PAGE_SIZE_OPTIONS[0] as number,
  })
  // A new search or filter goes back to the first page.
  const [lastFilters, setLastFilters] = useState({ search, status })
  if (lastFilters.search !== search || lastFilters.status !== status) {
    setLastFilters({ search, status })
    setPaging({ ...paging, page: 1 })
  }
  const params: HotelListParams = { ...paging, search, status }

  const hotels = useQuery({
    queryKey: platformHotelsQueryKeys.list(params),
    queryFn: () => fetchPlatformHotels(params),
    placeholderData: keepPreviousData,
  })
  const hasFilters = search !== '' || status !== ''

  return (
    <>
      <PageHeader
        title="Hoteles"
        description="Los hoteles clientes de StaySync."
        actions={
          canCreate && (
            <ButtonLink to="/admin/hoteles/nuevo">
              <Plus size={18} aria-hidden="true" />
              Nuevo hotel
            </ButtonLink>
          )
        }
      />
      <div className={styles.filters} role="search">
        <div className={styles.search}>
          <FormField label="Buscar">
            <TextField
              type="search"
              placeholder="Nombre o identificador"
              value={text}
              onChange={(event) => {
                setText(event.target.value)
              }}
            />
          </FormField>
        </div>
        <div className={styles.filter}>
          <FormField label="Estado">
            <Select
              options={HOTEL_STATUS_FILTER_OPTIONS}
              value={status}
              onChange={(event) => {
                setStatus(event.target.value as HotelStatus | '')
              }}
            />
          </FormField>
        </div>
      </div>
      <PageState
        isLoading={hotels.isPending}
        isError={hotels.isError}
        onRetry={() => {
          void hotels.refetch()
        }}
        isEmpty={hotels.data?.total === 0}
        empty={
          hasFilters
            ? {
                icon: Building2,
                title: 'Ningún hotel coincide con la búsqueda',
                description: 'Prueba con otro nombre o identificador, o cambia el estado.',
              }
            : {
                icon: Building2,
                title: 'Aún no hay hoteles',
                description: 'Cuando un super admin dé de alta un hotel, aparecerá aquí.',
              }
        }
      >
        <Table
          caption="Hoteles clientes de StaySync"
          columns={COLUMNS}
          rows={hotels.data?.items ?? []}
          getRowId={(hotel) => hotel.id}
          pagination={{
            page: paging.page,
            pageSize: paging.pageSize,
            totalRows: hotels.data?.total ?? 0,
            pageSizeOptions: PAGE_SIZE_OPTIONS,
            onPageChange: (page) => {
              setPaging({ ...paging, page })
            },
            onPageSizeChange: (pageSize) => {
              setPaging({ page: 1, pageSize })
            },
          }}
        />
      </PageState>
    </>
  )
}
