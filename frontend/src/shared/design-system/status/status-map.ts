/**
 * Single source of truth for the status colors: status -> Spanish label + color token prefix.
 * The colors themselves live in tokens.css as `<token>-bg` and `<token>-fg`.
 * A status is NEVER shown by color alone: StatusBadge always renders the label.
 */

export type RoomStatus = 'available' | 'occupied' | 'dirty' | 'cleaning' | 'out_of_service'

export type ReservationStatus =
  | 'pending_deposit'
  | 'confirmed'
  | 'in_house'
  | 'completed'
  | 'cancelled'
  | 'no_show'

/** Where an email of the log stands: waiting for the worker, delivered to the provider, or given up. */
export type EmailStatus = 'queued' | 'sent' | 'failed'

/** The follow-up of a maintenance report. */
export type MaintenanceStatus = 'open' | 'in_progress' | 'closed'

export type UserStatus = 'active' | 'inactive' | 'pending_activation'

/** Where a client hotel of StaySync stands (`hotels.status`): suspended or cancelled cannot log in. */
export type HotelStatus = 'trial' | 'active' | 'suspended' | 'cancelled'

/** Catalog records the manager can close without deleting (locations, room types). */
export type CatalogStatus = 'active' | 'inactive'

export interface StatusAppearance {
  /** Text shown to the user, in Spanish. */
  label: string
  /** CSS custom property prefix: `${token}-bg` and `${token}-fg` exist in tokens.css. */
  token: string
}

export const ROOM_STATUS_APPEARANCE: Record<RoomStatus, StatusAppearance> = {
  available: { label: 'Disponible', token: '--status-room-available' },
  occupied: { label: 'Ocupada', token: '--status-room-occupied' },
  dirty: { label: 'Sucia', token: '--status-room-dirty' },
  cleaning: { label: 'En limpieza', token: '--status-room-cleaning' },
  out_of_service: { label: 'Fuera de servicio', token: '--status-room-out-of-service' },
}

export const RESERVATION_STATUS_APPEARANCE: Record<ReservationStatus, StatusAppearance> = {
  pending_deposit: { label: 'Pendiente de anticipo', token: '--status-reservation-pending-deposit' },
  confirmed: { label: 'Confirmada', token: '--status-reservation-confirmed' },
  in_house: { label: 'En estancia', token: '--status-reservation-in-house' },
  completed: { label: 'Finalizada', token: '--status-reservation-completed' },
  cancelled: { label: 'Cancelada', token: '--status-reservation-cancelled' },
  no_show: { label: 'No-show', token: '--status-reservation-no-show' },
}

export const USER_STATUS_APPEARANCE: Record<UserStatus, StatusAppearance> = {
  active: { label: 'Activo', token: '--status-user-active' },
  inactive: { label: 'Inactivo', token: '--status-user-inactive' },
  pending_activation: { label: 'Pendiente de activar', token: '--status-user-pending-activation' },
}

export const EMAIL_STATUS_APPEARANCE: Record<EmailStatus, StatusAppearance> = {
  queued: { label: 'En cola', token: '--status-email-queued' },
  sent: { label: 'Enviado', token: '--status-email-sent' },
  failed: { label: 'Falló', token: '--status-email-failed' },
}

export const MAINTENANCE_STATUS_APPEARANCE: Record<MaintenanceStatus, StatusAppearance> = {
  open: { label: 'Abierto', token: '--status-maintenance-open' },
  in_progress: { label: 'En proceso', token: '--status-maintenance-in-progress' },
  closed: { label: 'Cerrado', token: '--status-maintenance-closed' },
}

export const HOTEL_STATUS_APPEARANCE: Record<HotelStatus, StatusAppearance> = {
  trial: { label: 'Prueba', token: '--status-hotel-trial' },
  active: { label: 'Activo', token: '--status-hotel-active' },
  suspended: { label: 'Suspendido', token: '--status-hotel-suspended' },
  cancelled: { label: 'Cancelado', token: '--status-hotel-cancelled' },
}

/** Locations are feminine in Spanish: «Activa» / «Inactiva». */
export const LOCATION_STATUS_APPEARANCE: Record<CatalogStatus, StatusAppearance> = {
  active: { label: 'Activa', token: '--status-catalog-active' },
  inactive: { label: 'Inactiva', token: '--status-catalog-inactive' },
}

/** Seasons are feminine too. */
export const SEASON_STATUS_APPEARANCE: Record<CatalogStatus, StatusAppearance> =
  LOCATION_STATUS_APPEARANCE

export const ROOM_TYPE_STATUS_APPEARANCE: Record<CatalogStatus, StatusAppearance> = {
  active: { label: 'Activo', token: '--status-catalog-active' },
  inactive: { label: 'Inactivo', token: '--status-catalog-inactive' },
}

/** Extra charges are masculine: «Activo» / «Inactivo». */
export const EXTRA_CHARGE_STATUS_APPEARANCE: Record<CatalogStatus, StatusAppearance> =
  ROOM_TYPE_STATUS_APPEARANCE

export const ROOM_STATUSES = Object.keys(ROOM_STATUS_APPEARANCE) as RoomStatus[]
export const RESERVATION_STATUSES = Object.keys(RESERVATION_STATUS_APPEARANCE) as ReservationStatus[]
export const HOTEL_STATUSES = Object.keys(HOTEL_STATUS_APPEARANCE) as HotelStatus[]
export const USER_STATUSES = Object.keys(USER_STATUS_APPEARANCE) as UserStatus[]
