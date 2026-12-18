import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { ReceiptText } from 'lucide-react'
import { useSearchParams } from 'react-router'

import { hotelSessionStore, useSession } from '../../shared/auth'
import {
  Button,
  ButtonLink,
  FormField,
  PageHeader,
  PageState,
  Pagination,
  Select,
  Table,
  TextField,
  useIsDesktop,
  type SelectOption,
  type TableColumn,
} from '../../shared/design-system'
import { formatDateTime, formatMxn, type TimeZone } from '../../shared/format'
import { fetchActiveLocations } from '../availability/availability-api'
import { fetchUsers } from '../users/users-api'
import {
  cashQueryKeys,
  fetchCashCuts,
  MY_SHIFT_PATH,
  type CashCutRecord,
} from './cash-api'
import {
  cutParamsFromSearch,
  hasActiveCutFilters,
  PAGE_SIZE_OPTIONS,
  searchFromCutParams,
} from './cash-cut-params'
import { DifferenceText } from './DifferenceText'
import styles from './CashCutsPage.module.css'

const STAFF_LIMIT = 100

function differenceOf(cut: CashCutRecord): number {
  return Number(cut.summary.cash_difference ?? 0)
}

/** A shortfall (negative difference) is the row the manager has to look at: it is marked in red. */
function rowClass(cut: CashCutRecord): string | undefined {
  return differenceOf(cut) < 0 ? styles.shortfall : undefined
}

function columnsFor(timeZone: TimeZone, showCashier: boolean): TableColumn<CashCutRecord>[] {
  const columns: TableColumn<CashCutRecord>[] = [
    { id: 'closed', header: 'Cierre', cell: (cut) => formatDateTime(cut.closed_at, timeZone) },
    { id: 'location', header: 'Locación', cell: (cut) => cut.location_name },
  ]
  if (showCashier) columns.push({ id: 'cashier', header: 'Recepcionista', cell: (cut) => cut.user_name })
  columns.push(
    { id: 'total', header: 'Cobrado', align: 'end', cell: (cut) => formatMxn(cut.summary.total_collected) },
    { id: 'expected', header: 'Esperado', align: 'end', cell: (cut) => formatMxn(cut.summary.expected_cash) },
    {
      id: 'counted',
      header: 'Contado',
      align: 'end',
      cell: (cut) => formatMxn(cut.summary.counted_cash ?? 0),
    },
    {
      id: 'difference',
      header: 'Diferencia',
      align: 'end',
      cell: (cut) => <DifferenceText difference={differenceOf(cut)} />,
    },
  )
  return columns
}

/**
 * `/caja/cortes`: the closed shifts. The receptionist sees only their own; the manager sees all and
 * filters by receptionist, location and closing day. The filters live in the URL (HU-23).
 */
export function Component() {
  const [searchParams, setSearchParams] = useSearchParams()
  const params = cutParamsFromSearch(searchParams)
  const isDesktop = useIsDesktop()
  const session = useSession(hotelSessionStore)
  const isManager = session?.user.role === 'manager'
  const timeZone = session?.user.hotel_timezone ?? 'America/Mexico_City'

  /** A filter goes back to the first page; changing the page itself keeps it. */
  function update(changes: Partial<typeof params>) {
    setSearchParams(searchFromCutParams({ ...params, page: 1, ...changes }))
  }

  const locations = useQuery({
    queryKey: ['locations', 'active'],
    queryFn: fetchActiveLocations,
    enabled: isManager,
  })
  const staff = useQuery({
    queryKey: cashQueryKeys.staff,
    queryFn: () => fetchUsers({ page: 1, pageSize: STAFF_LIMIT, role: '', status: '' }),
    enabled: isManager,
  })
  const cuts = useQuery({
    queryKey: cashQueryKeys.cuts(params),
    queryFn: () => fetchCashCuts(params),
    placeholderData: keepPreviousData,
  })

  const cashiers: SelectOption[] = [
    { value: '', label: 'Todos' },
    ...(staff.data?.items ?? [])
      .filter((user) => user.role !== 'housekeeping')
      .map((user) => ({ value: String(user.id), label: user.full_name })),
  ]
  const locationOptions: SelectOption[] = [
    { value: '', label: 'Todas las locaciones' },
    ...(locations.data ?? []).map((location) => ({
      value: String(location.id),
      label: location.name,
    })),
  ]

  const filtered = hasActiveCutFilters(params)
  const rows = cuts.data?.items ?? []
  const total = cuts.data?.total ?? 0
  const pagination = {
    page: params.page,
    pageSize: params.pageSize,
    totalRows: total,
    pageSizeOptions: PAGE_SIZE_OPTIONS,
    onPageChange: (page: number) => {
      update({ page })
    },
    onPageSizeChange: (pageSize: number) => {
      update({ pageSize })
    },
  }

  return (
    <>
      <PageHeader
        title="Cortes de caja"
        description={
          isManager
            ? 'Los turnos cerrados del hotel. Los faltantes aparecen en rojo.'
            : 'Tus turnos cerrados. Los faltantes aparecen en rojo.'
        }
        actions={
          <ButtonLink to={MY_SHIFT_PATH} variant="secondary">
            Mi turno
          </ButtonLink>
        }
      />
      {isManager && (
        <form
          className={styles.filters}
          role="search"
          aria-label="Filtros de cortes"
          onSubmit={(event) => {
            event.preventDefault()
          }}
        >
          <div className={styles.filter}>
            <FormField label="Recepcionista">
              <Select
                options={cashiers}
                value={params.userId}
                onChange={(event) => {
                  update({ userId: event.target.value })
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
          <div className={styles.filter}>
            <FormField label="Cerrados desde">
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
            <FormField label="Cerrados hasta">
              <TextField
                type="date"
                value={params.dateTo}
                onChange={(event) => {
                  update({ dateTo: event.target.value })
                }}
              />
            </FormField>
          </div>
          {filtered && (
            <Button
              variant="ghost"
              onClick={() => {
                setSearchParams(new URLSearchParams())
              }}
            >
              Limpiar filtros
            </Button>
          )}
        </form>
      )}
      <PageState
        isLoading={cuts.isPending}
        isError={cuts.isError}
        onRetry={() => {
          void cuts.refetch()
        }}
        errorMessage="No pudimos cargar los cortes. Inténtalo de nuevo."
        isEmpty={cuts.data?.total === 0}
        empty={
          filtered
            ? {
                icon: ReceiptText,
                title: 'Ningún corte coincide con los filtros',
                description: 'Cambia o limpia los filtros para ver más cortes.',
              }
            : {
                icon: ReceiptText,
                title: 'Aún no hay cortes',
                description: 'Aparecerán aquí cuando cierres un turno.',
              }
        }
      >
        {isDesktop ? (
          <Table
            caption="Cortes de caja"
            columns={columnsFor(timeZone, isManager)}
            rows={rows}
            getRowId={(cut) => cut.shift_id}
            rowClassName={rowClass}
            pagination={pagination}
          />
        ) : (
          <>
            <ul className={styles.cards} aria-label="Cortes de caja">
              {rows.map((cut) => (
                <li key={cut.shift_id}>
                  <CutCard cut={cut} timeZone={timeZone} showCashier={isManager} />
                </li>
              ))}
            </ul>
            <Pagination {...pagination} />
          </>
        )}
      </PageState>
    </>
  )
}

/** The phone version of a row. */
function CutCard({
  cut,
  timeZone,
  showCashier,
}: {
  cut: CashCutRecord
  timeZone: TimeZone
  showCashier: boolean
}) {
  return (
    <article className={`${styles.card} ${rowClass(cut) ?? ''}`}>
      <header className={styles.cardHeader}>
        <strong>{cut.location_name}</strong>
        <DifferenceText difference={differenceOf(cut)} />
      </header>
      <p className={styles.cardMeta}>
        {formatDateTime(cut.closed_at, timeZone)}
        {showCashier && ` · ${cut.user_name}`}
      </p>
      <dl className={styles.amounts}>
        <div>
          <dt>Cobrado</dt>
          <dd>{formatMxn(cut.summary.total_collected)}</dd>
        </div>
        <div>
          <dt>Esperado</dt>
          <dd>{formatMxn(cut.summary.expected_cash)}</dd>
        </div>
        <div>
          <dt>Contado</dt>
          <dd>{formatMxn(cut.summary.counted_cash ?? 0)}</dd>
        </div>
      </dl>
    </article>
  )
}
