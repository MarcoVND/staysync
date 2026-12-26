import { useQuery } from '@tanstack/react-query'
import { Wrench } from 'lucide-react'
import { Link, useSearchParams } from 'react-router'

import { hotelSessionStore, useSession } from '../../shared/auth'
import {
  ButtonLink,
  FormField,
  PageHeader,
  PageState,
  Pagination,
  Select,
  StatusBadge,
} from '../../shared/design-system'
import { formatDateTime, type TimeZone } from '../../shared/format'
import { fetchActiveLocations } from '../availability/availability-api'
import type { MaintenanceReport } from './maintenance-api'
import {
  filtersFromSearch,
  PAGE_SIZE_OPTIONS,
  searchFromFilters,
  STATUS_OPTIONS,
  statusFilterFrom,
  type MaintenanceFilters,
} from './maintenance-filters'
import { maintenanceReportPath, REPORT_FAILURE_PATH } from './maintenance-paths'
import { useMaintenanceReports } from './use-maintenance'
import styles from './Maintenance.module.css'

/**
 * `/mantenimiento`: the failures reported in the hotel, the latest first (HU-28). It starts with the ones
 * that are not closed; the filters by status and location live in the URL. The front desk opens it.
 */
export function Component() {
  const [searchParams, setSearchParams] = useSearchParams()
  const filters = filtersFromSearch(searchParams)
  const session = useSession(hotelSessionStore)
  const timeZone = session?.user.hotel_timezone ?? 'America/Mexico_City'
  const reports = useMaintenanceReports(filters)
  const locations = useQuery({
    queryKey: ['locations', 'active'],
    queryFn: fetchActiveLocations,
  })

  /** A filter goes back to the first page; changing the page itself keeps it. */
  function update(changes: Partial<MaintenanceFilters>) {
    setSearchParams(searchFromFilters({ ...filters, page: 1, ...changes }))
  }

  return (
    <>
      <PageHeader
        title="Mantenimiento"
        description="Las fallas reportadas y su seguimiento."
        actions={
          <ButtonLink to={REPORT_FAILURE_PATH} variant="secondary">
            Reportar falla
          </ButtonLink>
        }
      />
      <form
        className={styles.filters}
        role="search"
        aria-label="Filtros de mantenimiento"
        onSubmit={(event) => {
          event.preventDefault()
        }}
      >
        <FormField label="Estado">
          <Select
            options={STATUS_OPTIONS}
            value={filters.status}
            onChange={(event) => {
              update({ status: statusFilterFrom(event.target.value) })
            }}
          />
        </FormField>
        <FormField label="Locación">
          <Select
            options={[
              { value: '', label: 'Todas las locaciones' },
              ...(locations.data ?? []).map((location) => ({
                value: String(location.id),
                label: location.name,
              })),
            ]}
            value={filters.locationId}
            onChange={(event) => {
              update({ locationId: event.target.value })
            }}
          />
        </FormField>
      </form>
      <PageState
        isLoading={reports.isPending}
        isError={reports.isError && reports.data === undefined}
        errorMessage="No pudimos cargar los reportes. Inténtalo de nuevo."
        onRetry={() => void reports.refetch()}
        isEmpty={reports.data?.total === 0}
        empty={{
          icon: Wrench,
          title: 'No hay reportes que mostrar',
          description: 'Cambia los filtros para ver otros reportes, como los ya cerrados.',
        }}
      >
        <ul className={styles.cards} aria-label="Reportes de mantenimiento">
          {(reports.data?.items ?? []).map((report) => (
            <li key={report.id}>
              <ReportCard report={report} timeZone={timeZone} />
            </li>
          ))}
        </ul>
        <Pagination
          page={filters.page}
          pageSize={filters.pageSize}
          totalRows={reports.data?.total ?? 0}
          pageSizeOptions={PAGE_SIZE_OPTIONS}
          onPageChange={(page) => {
            update({ page })
          }}
          onPageSizeChange={(pageSize) => {
            update({ pageSize })
          }}
        />
      </PageState>
    </>
  )
}

function ReportCard({ report, timeZone }: { report: MaintenanceReport; timeZone: TimeZone }) {
  return (
    <article className={styles.card}>
      <header className={styles.cardHeader}>
        <Link to={maintenanceReportPath(report.id)} className={styles.cardLink}>
          Habitación {report.room.code}
        </Link>
        <StatusBadge kind="maintenance" status={report.status} />
      </header>
      <p className={styles.excerpt}>{report.description}</p>
      <p className={styles.muted}>
        {report.room.location_name} · {report.reported_by.full_name} ·{' '}
        {formatDateTime(report.created_at, timeZone)}
        {report.has_photo && ' · Con foto'}
      </p>
      {report.blocks_room && report.status !== 'closed' && (
        <p className={styles.blocks}>Impide usar la habitación</p>
      )}
    </article>
  )
}
