import { useParams } from 'react-router'

import { Card, CardHeader } from '../../shared/design-system'
import { SentEmailsTab } from '../reservations/SentEmailsTab'
import { PlaceholderPage } from './PlaceholderPage'

/** One lightweight page per module that has no screen yet. Each is lazy-loaded by the router. */

export function ReservationsPage() {
  return <PlaceholderPage title="Reservaciones" description="Crea, consulta y administra las reservaciones del hotel." />
}

/** HU-14 builds the detail with tabs; until then the «Correos enviados» tab (HU-29) shows below the placeholder. */
export function ReservationDetailPage() {
  const reservationId = Number(useParams().id)
  return (
    <>
      <PlaceholderPage title="Reservación" description="El detalle, los pagos y el estado de la reservación." />
      {Number.isInteger(reservationId) && reservationId > 0 && (
        <Card>
          <CardHeader title="Correos enviados" description="Los correos que recibió el huésped por esta reservación." />
          <SentEmailsTab reservationId={reservationId} />
        </Card>
      )}
    </>
  )
}

export function RoomsPage() {
  return <PlaceholderPage title="Habitaciones" description="Estado y catálogo de las habitaciones." />
}

export function CleaningPage() {
  return <PlaceholderPage title="Limpieza" description="Tareas de limpieza y estado de las habitaciones." />
}

export function CashPage() {
  return <PlaceholderPage title="Caja" description="Turnos, cobros y movimientos de efectivo." />
}

export function MyShiftPage() {
  return <PlaceholderPage title="Mi turno" description="Tu turno de caja abierto, sus cobros y el corte." />
}

export function MaintenancePage() {
  return <PlaceholderPage title="Mantenimiento" description="Fallas reportadas y su seguimiento." />
}

export function ReportsPage() {
  return <PlaceholderPage title="Reportes" description="Ocupación, ingresos y desempeño del hotel." />
}

export function MyTasksPage() {
  return <PlaceholderPage title="Mis tareas" description="Las habitaciones que tienes asignadas." />
}

export function PendingTasksPage() {
  return <PlaceholderPage title="Pendientes" description="Habitaciones de tu locación que esperan limpieza." />
}

export function ReportIssuePage() {
  return <PlaceholderPage title="Reportar falla" description="Avisa de una falla que encontraste en una habitación." />
}

export function NotificationsPage() {
  return <PlaceholderPage title="Notificaciones" description="Avisos para ti." />
}
