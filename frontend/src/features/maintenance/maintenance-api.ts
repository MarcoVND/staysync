import { hotelClient } from '../../shared/auth'
import type { MaintenanceStatus, RoomStatus } from '../../shared/design-system'
import type { MaintenanceFilters } from './maintenance-filters'
import { statusesOf } from './maintenance-filters'

export interface MaintenancePerson {
  id: number
  full_name: string
}

/** A report of `GET /api/mantenimiento`. Instants are ISO 8601 strings. */
export interface MaintenanceReport {
  id: number
  room: {
    id: number
    code: string
    location_id: number
    location_name: string
    /** The status the room has now: after closing a report, how it was left. */
    status: RoomStatus
  }
  description: string
  status: MaintenanceStatus
  blocks_room: boolean
  /** The photo is downloaded apart (`fetchReportPhoto`). */
  has_photo: boolean
  reported_by: MaintenancePerson
  created_at: string
  resolution_notes: string | null
  closed_by: MaintenancePerson | null
  closed_at: string | null
}

export interface MaintenanceReportPage {
  items: MaintenanceReport[]
  total: number
  page: number
  page_size: number
}

export interface FailureInput {
  roomId: number
  description: string
  blocksRoom: boolean
  photo: File | null
}

/** A room a failure can be reported in. */
export interface ReportableRoom {
  id: number
  code: string
  location: { id: number; name: string }
}

export const maintenanceQueryKeys = {
  // The root the realtime events invalidate (`MAINTENANCE_KEY`).
  all: ['maintenance'] as const,
  list: (filters: MaintenanceFilters) => ['maintenance', 'list', filters] as const,
  detail: (reportId: number) => ['maintenance', 'detail', reportId] as const,
  // Not under the root on purpose: a photo never changes, an event must not download it again.
  photo: (reportId: number) => ['maintenance-photo', reportId] as const,
  // Under the root of the rooms (`ROOMS_KEY`).
  rooms: (locationId: number | null) => ['rooms', 'reportable', locationId] as const,
}

export function fetchMaintenanceReports(filters: MaintenanceFilters): Promise<MaintenanceReportPage> {
  const query = new URLSearchParams()
  for (const status of statusesOf(filters.status)) query.append('status', status)
  if (filters.locationId) query.set('location_id', filters.locationId)
  query.set('page', String(filters.page))
  query.set('page_size', String(filters.pageSize))
  return hotelClient.request<MaintenanceReportPage>(`/mantenimiento?${query.toString()}`)
}

export function fetchMaintenanceReport(reportId: number): Promise<MaintenanceReport> {
  return hotelClient.request<MaintenanceReport>(`/mantenimiento/${String(reportId)}`)
}

export function fetchReportPhoto(reportId: number, signal?: AbortSignal): Promise<Blob> {
  return hotelClient.download(`/mantenimiento/reportes/${String(reportId)}/foto`, { signal })
}

/** The active rooms, all or the ones of a location. */
export function fetchReportableRooms(locationId: number | null): Promise<ReportableRoom[]> {
  const query = locationId === null ? '' : `?location_id=${String(locationId)}`
  return hotelClient.request<ReportableRoom[]>(`/habitaciones${query}`)
}

export function reportFailure(input: FailureInput): Promise<MaintenanceReport> {
  const form = new FormData()
  form.set('room_id', String(input.roomId))
  form.set('description', input.description)
  form.set('blocks_room', String(input.blocksRoom))
  if (input.photo) form.set('photo', input.photo)
  return hotelClient.request<MaintenanceReport>('/mantenimiento', { method: 'POST', body: form })
}

export function startRepair(reportId: number): Promise<MaintenanceReport> {
  return hotelClient.request<MaintenanceReport>(`/mantenimiento/${String(reportId)}`, {
    method: 'PATCH',
    body: { status: 'in_progress' },
  })
}

export function closeReport(reportId: number, resolutionNotes: string): Promise<MaintenanceReport> {
  return hotelClient.request<MaintenanceReport>(`/mantenimiento/${String(reportId)}/cerrar`, {
    method: 'POST',
    body: { resolution_notes: resolutionNotes },
  })
}
