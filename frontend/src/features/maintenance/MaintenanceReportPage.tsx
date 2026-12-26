import { ArrowLeft, FileX } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { useParams } from 'react-router'

import { hotelSessionStore, useCan, useSession } from '../../shared/auth'
import { Button, ButtonLink, PageHeader, PageState, StatusBadge } from '../../shared/design-system'
import { formatDateTime } from '../../shared/format'
import { CloseReportDialog } from './CloseReportDialog'
import type { MaintenanceReport } from './maintenance-api'
import { MAINTENANCE_PATH } from './maintenance-paths'
import { ReportPhoto } from './ReportPhoto'
import { isNotFound, useMaintenanceReport, useStartRepair } from './use-maintenance'
import styles from './Maintenance.module.css'

/**
 * `/mantenimiento/:id`: a report with its photo (HU-28). Only the manager (`configuration`, the module the
 * API asks for) takes it «En proceso» and closes it with notes; the receptionist only consults it.
 */
export function Component() {
  const reportId = Number(useParams().id)
  const session = useSession(hotelSessionStore)
  const can = useCan()
  const query = useMaintenanceReport(reportId)
  const timeZone = session?.user.hotel_timezone ?? 'America/Mexico_City'
  const report = query.data
  const missing = isNotFound(query.error)

  return (
    <>
      <PageHeader
        title={report ? `Falla en la habitación ${report.room.code}` : 'Reporte de falla'}
        description={report?.room.location_name}
        actions={
          <ButtonLink to={MAINTENANCE_PATH} variant="ghost">
            <ArrowLeft size={18} aria-hidden="true" /> Mantenimiento
          </ButtonLink>
        }
      />
      <PageState
        isLoading={query.isPending}
        isError={query.isError && !missing && report === undefined}
        errorMessage="No pudimos cargar el reporte. Inténtalo de nuevo."
        onRetry={() => void query.refetch()}
        isEmpty={missing || report === undefined}
        empty={{
          icon: FileX,
          title: 'No encontramos este reporte',
          description: 'Revisa la lista de reportes en «Mantenimiento».',
        }}
      >
        {report && (
          <div className={styles.detail}>
            <section className={styles.card} aria-label="Datos del reporte">
              <header className={styles.cardHeader}>
                <StatusBadge kind="maintenance" status={report.status} />
              </header>
              <p className={styles.description}>{report.description}</p>
              <dl className={styles.facts}>
                <Fact label="Reportó">{report.reported_by.full_name}</Fact>
                <Fact label="Fecha">{formatDateTime(report.created_at, timeZone)}</Fact>
                <Fact label="Impide usar la habitación">{report.blocks_room ? 'Sí' : 'No'}</Fact>
                <Fact label="Habitación">
                  <StatusBadge kind="room" status={report.room.status} />
                </Fact>
                {report.closed_at !== null && (
                  <>
                    <Fact label="Cerró">{report.closed_by?.full_name ?? '—'}</Fact>
                    <Fact label="Fecha de cierre">{formatDateTime(report.closed_at, timeZone)}</Fact>
                    <Fact label="Cómo se resolvió">{report.resolution_notes ?? '—'}</Fact>
                  </>
                )}
              </dl>
            </section>
            {report.has_photo && <ReportPhoto reportId={report.id} roomCode={report.room.code} />}
            {can('configuration') && report.status !== 'closed' && <FollowUp report={report} />}
          </div>
        )}
      </PageState>
    </>
  )
}

function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <>
      <dt>{label}</dt>
      <dd>{children}</dd>
    </>
  )
}

function FollowUp({ report }: { report: MaintenanceReport }) {
  const start = useStartRepair(report.id)
  const [closing, setClosing] = useState(false)
  return (
    <div className={styles.actions} role="group" aria-label="Seguimiento del reporte">
      {report.status === 'open' && (
        <Button
          variant="secondary"
          requiresConnection
          loading={start.isPending}
          onClick={() => {
            start.mutate()
          }}
        >
          Pasar a En proceso
        </Button>
      )}
      <Button
        onClick={() => {
          setClosing(true)
        }}
      >
        Cerrar reporte
      </Button>
      <CloseReportDialog
        report={report}
        open={closing}
        onClose={() => {
          setClosing(false)
        }}
      />
    </div>
  )
}
