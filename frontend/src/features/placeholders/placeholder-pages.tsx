import { PlaceholderPage } from './PlaceholderPage'

/** One lightweight page per module that has no screen yet. Each is lazy-loaded by the router. */

export function ReportsPage() {
  return <PlaceholderPage title="Reportes" description="Ocupación, ingresos y desempeño del hotel." />
}

export function NotificationsPage() {
  return <PlaceholderPage title="Notificaciones" description="Avisos para ti." />
}
