import { PlaceholderPage } from './PlaceholderPage'

/** One lightweight page per module that has no screen yet. Each is lazy-loaded by the router. */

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

export function RescheduleReservationPage() {
  return <PlaceholderPage title="Reprogramar reservación" description="Próximamente." />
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
