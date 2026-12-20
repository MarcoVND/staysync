import { ROOM_STATUS_APPEARANCE } from '../../shared/design-system'
import { formatCalendarDate } from '../../shared/format'
import type { CleaningTaskStatus, MaintenanceStatus, RoomBoardEntry } from './room-board-api'

export const CLEANING_STATUS_LABELS: Record<CleaningTaskStatus, string> = {
  pending: 'Pendiente',
  assigned: 'Asignada',
  in_progress: 'En limpieza',
}

export const MAINTENANCE_STATUS_LABELS: Record<MaintenanceStatus, string> = {
  open: 'Abierto',
  in_progress: 'En proceso',
}

export function stayDates(checkInDate: string, checkOutDate: string): string {
  return `${formatCalendarDate(checkInDate)} – ${formatCalendarDate(checkOutDate)}`
}

/** Who is responsible for the cleaning, in words: the name, or that nobody has taken the task yet. */
export function cleaningResponsible(room: RoomBoardEntry): string | null {
  const task = room.cleaning_task
  if (task === null) return null
  return task.assignee?.full_name ?? 'Sin asignar'
}

/** What a screen reader says for the card: everything the card shows, in one sentence (the color is never the only cue). */
export function describeRoom(room: RoomBoardEntry): string {
  const parts = [
    `Habitación ${room.code}`,
    room.room_type.name,
    ROOM_STATUS_APPEARANCE[room.status].label,
  ]
  if (room.current_guest) parts.push(`Huésped: ${room.current_guest.name}`)
  const responsible = cleaningResponsible(room)
  if (responsible !== null) parts.push(`Limpieza: ${responsible}`)
  return parts.join('. ')
}
