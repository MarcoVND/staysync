import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { CalendarX } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router'

import {
  Button,
  ButtonLink,
  Checkbox,
  FormField,
  PageHeader,
  PageState,
  Pagination,
  RESERVATION_STATUS_APPEARANCE,
  RESERVATION_STATUSES,
  Select,
  StatusBadge,
  Table,
  TextField,
  useIsDesktop,
  type ReservationStatus,
  type SelectOption,
  type TableColumn,
} from '../../shared/design-system'
import { formatCalendarDate, formatMxn } from '../../shared/format'
import { useFallbackPolling } from '../../shared/realtime'
import { useDebouncedValue } from '../../shared/hooks/use-debounced-value'
import { fetchActiveLocations } from '../availability/availability-api'
import {
  hasActiveFilters,
  PAGE_SIZE_OPTIONS,
  paramsFromSearch,
  searchFromParams,
} from './reservation-list-params'
import {
  fetchReservations,
  reservationQueryKeys,
  type ReservationListParams,
  type ReservationSummary,
} from './reservations-api'
import styles from './ReservationsPage.module.css'

const SEARCH_DELAY_MS = 300
const NEW_RESERVATION_PATH = '/reservaciones/nueva'

function stayOf(reservation: ReservationSummary): string {
  if (reservation.check_in_date === null || reservation.check_out_date === null) return '—'
  return `${formatCalendarDate(reservation.check_in_date)} – ${formatCalendarDate(reservation.check_out_date)}`
}

/** Saldo is what the guest still owes: highlighted when there is something to collect. */
function Balance({ amount }: { amount: string }) {
  return <span className={Number(amount) > 0 ? styles.owing : undefined}>{formatMxn(amount)}</span>
}

const COLUMNS: TableColumn<ReservationSummary>[] = [
  {
    id: 'folio',
    header: 'Folio',
    cell: (reservation) => (
      <Link to={`/reservaciones/${String(reservation.id)}`} className={styles.folioLink}>
        {reservation.folio}
      </Link>
    ),
  },
  {
    id: 'guest',
    header: 'Huésped',
    cell: (reservation) => reservation.guest_name,
  },
  {
    id: 'status',
    header: 'Estado',
    cell: (reservation) => <StatusBadge kind="reservation" status={reservation.status} />,
  },
  { id: 'stay', header: 'Estancia', cell: stayOf },
  {
    id: 'rooms',
    header: 'Habitaciones',
    cell: (reservation) => reservation.room_codes.join(', '),
  },
  { id: 'total', header: 'Total', align: 'end', cell: (reservation) => formatMxn(reservation.total) },
  { id: 'paid', header: 'Pagado', align: 'end', cell: (reservation) => formatMxn(reservation.paid_total) },
  {
    id: 'balance',
    header: 'Saldo',
    align: 'end',
    cell: (reservation) => <Balance amount={reservation.balance_due} />,
  },
]

/**
 * `/reservaciones`: every reservation of the hotel. The filters (status, dates, location, search and
 * page) live in the URL, so a filtered list can be shared or reloaded (HU-14, RF-18).
 */
export function Component() {
  const [searchParams, setSearchParams] = useSearchParams()
  const params = paramsFromSearch(searchParams)
  const isDesktop = useIsDesktop()

  // The typed text goes to the URL after a pause; the URL is the source of truth for the rest.
  const [searchText, setSearchText] = useState(params.q)
  const debouncedText = useDebouncedValue(searchText.trim(), SEARCH_DELAY_MS)
  useEffect(() => {
    if (debouncedText === params.q) return
    setSearchParams(searchFromParams({ ...params, q: debouncedText, page: 1 }), { replace: true })
    // Only the debounced text decides: `params` is rebuilt from the URL on each render.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [debouncedText])

  /** A filter goes back to the first page; changing the page itself keeps it. */
  function update(changes: Partial<ReservationListParams>) {
    setSearchParams(searchFromParams({ ...params, page: 1, ...changes }))
  }

  const locations = useQuery({ queryKey: ['locations', 'active'], queryFn: fetchActiveLocations })
  const refetchInterval = useFallbackPolling()
  const reservations = useQuery({
    queryKey: reservationQueryKeys.list(params),
    refetchInterval,
    queryFn: () => fetchReservations(params),
    placeholderData: keepPreviousData,
  })

  const locationOptions: SelectOption[] = [
    { value: '', label: 'Todas las locaciones' },
    ...(locations.data ?? []).map((location) => ({
      value: String(location.id),
      label: location.name,
    })),
  ]

  function toggleStatus(status: ReservationStatus, checked: boolean) {
    const statuses = checked
      ? [...params.statuses, status]
      : params.statuses.filter((current) => current !== status)
    update({ statuses })
  }

  const filtered = hasActiveFilters(params)
  const rows = reservations.data?.items ?? []
  const total = reservations.data?.total ?? 0

  return (
    <>
      <PageHeader
        title="Reservaciones"
        description="Consulta el estado de cada reservación y de cuánto es su saldo."
        actions={
          <ButtonLink to={NEW_RESERVATION_PATH}>
            Nueva reservación
          </ButtonLink>
        }
      />
      <form
        className={styles.filters}
        role="search"
        aria-label="Filtros de reservaciones"
        onSubmit={(event) => {
          event.preventDefault()
        }}
      >
        <div className={styles.searchField}>
          <FormField label="Buscar" help="Por folio o nombre del huésped.">
            <TextField
              type="search"
              autoComplete="off"
              value={searchText}
              onChange={(event) => {
                setSearchText(event.target.value)
              }}
            />
          </FormField>
        </div>
        <div className={styles.filter}>
          <FormField label="Estancia desde">
            <TextField
              type="date"
              value={params.dateFrom}
              onChange={(event) => {
                update({ dateFrom: event.target.value })
              }}
            />
          </FormField>
        </div>
        <div className={styles.filter}>
          <FormField label="Estancia hasta">
            <TextField
              type="date"
              value={params.dateTo}
              onChange={(event) => {
                update({ dateTo: event.target.value })
              }}
            />
          </FormField>
        </div>
        <div className={styles.filter}>
          <FormField label="Locación">
            <Select
              options={locationOptions}
              value={params.locationId}
              onChange={(event) => {
                update({ locationId: event.target.value })
              }}
            />
          </FormField>
        </div>
        <fieldset className={styles.statuses}>
          <legend>Estado</legend>
          <div className={styles.statusOptions}>
            {RESERVATION_STATUSES.map((status) => (
              <Checkbox
                key={status}
                label={RESERVATION_STATUS_APPEARANCE[status].label}
                checked={params.statuses.includes(status)}
                onChange={(event) => {
                  toggleStatus(status, event.target.checked)
                }}
              />
            ))}
          </div>
        </fieldset>
        {filtered && (
          <Button
            variant="ghost"
            onClick={() => {
              setSearchText('')
              setSearchParams(new URLSearchParams())
            }}
          >
            Limpiar filtros
          </Button>
        )}
      </form>
      <PageState
        isLoading={reservations.isPending}
        isError={reservations.isError}
        onRetry={() => {
          void reservations.refetch()
        }}
        errorMessage="No pudimos cargar las reservaciones. Inténtalo de nuevo."
        isEmpty={reservations.data?.total === 0}
        empty={
          filtered
            ? {
                icon: CalendarX,
                title: 'Ninguna reservación coincide con los filtros',
                description: 'Cambia o limpia los filtros para ver más reservaciones.',
              }
            : {
                icon: CalendarX,
                title: 'Aún no hay reservaciones',
                description: 'Crea la primera desde «Nueva reservación».',
              }
        }
      >
        {isDesktop ? (
          <Table
            caption="Reservaciones"
            columns={COLUMNS}
            rows={rows}
            getRowId={(reservation) => reservation.id}
            pagination={{
              page: params.page,
              pageSize: params.pageSize,
              totalRows: total,
              pageSizeOptions: PAGE_SIZE_OPTIONS,
              onPageChange: (page) => {
                update({ page })
              },
              onPageSizeChange: (pageSize) => {
                update({ pageSize })
              },
            }}
          />
        ) : (
          <>
            <ul className={styles.cards} aria-label="Reservaciones">
              {rows.map((reservation) => (
                <li key={reservation.id}>
                  <ReservationCard reservation={reservation} />
                </li>
              ))}
            </ul>
            <Pagination
              page={params.page}
              pageSize={params.pageSize}
              totalRows={total}
              pageSizeOptions={PAGE_SIZE_OPTIONS}
              onPageChange={(page) => {
                update({ page })
              }}
              onPageSizeChange={(pageSize) => {
                update({ pageSize })
              }}
            />
          </>
        )}
      </PageState>
    </>
  )
}

/** The phone version of a row: the whole card opens the reservation. */
function ReservationCard({ reservation }: { reservation: ReservationSummary }) {
  return (
    <article className={styles.card}>
      <header className={styles.cardHeader}>
        <Link to={`/reservaciones/${String(reservation.id)}`} className={styles.cardLink}>
          {reservation.folio}
        </Link>
        <StatusBadge kind="reservation" status={reservation.status} />
      </header>
      <p className={styles.cardGuest}>{reservation.guest_name}</p>
      <p className={styles.cardMeta}>
        {stayOf(reservation)}
        {reservation.room_codes.length > 0 && ` · Hab. ${reservation.room_codes.join(', ')}`}
      </p>
      <dl className={styles.amounts}>
        <div>
          <dt>Total</dt>
          <dd>{formatMxn(reservation.total)}</dd>
        </div>
        <div>
          <dt>Pagado</dt>
          <dd>{formatMxn(reservation.paid_total)}</dd>
        </div>
        <div>
          <dt>Saldo</dt>
          <dd>
            <Balance amount={reservation.balance_due} />
          </dd>
        </div>
      </dl>
    </article>
  )
}
