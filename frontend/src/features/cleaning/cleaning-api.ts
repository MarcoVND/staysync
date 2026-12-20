import { hotelClient } from '../../shared/auth'

/** The statuses the cleaning screen shows (cancelled tasks are never listed). */
export type CleaningTaskStatus = 'pending' | 'assigned' | 'in_progress' | 'done'

export interface CleaningPerson {
  id: number
  full_name: string
}

/** One card of `GET /api/limpieza/tareas`. Instants are ISO 8601 strings. */
export interface CleaningTask {
  id: number
  status: CleaningTaskStatus
  room: {
    id: number
    code: string
    location_id: number
    location_name: string
  }
  created_at: string
  assignee: CleaningPerson | null
  /** `null` with an `assignee`: the employee took the task themselves. */
  assigned_by: CleaningPerson | null
  assigned_at: string | null
  started_at: string | null
  finished_at: string | null
}

/** An active housekeeping employee of a location, with the tasks they have open. */
export interface CleaningStaffMember {
  id: number
  full_name: string
  open_tasks: number
}

export interface CleaningTaskFilters {
  locationId: number | null
}

export const cleaningQueryKeys = {
  // The root the realtime events invalidate (`CLEANING_KEY`): the tasks and the staff live under it.
  all: ['cleaning'] as const,
  tasks: (filters: CleaningTaskFilters) => ['cleaning', 'tasks', filters.locationId] as const,
  staff: (locationId: number) => ['cleaning', 'staff', locationId] as const,
  // The screens of the cleaning staff (HU-26).
  pending: ['cleaning', 'pending'] as const,
  mine: ['cleaning', 'mine'] as const,
}

export function fetchCleaningTasks(filters: CleaningTaskFilters): Promise<CleaningTask[]> {
  const query = filters.locationId === null ? '' : `?location_id=${String(filters.locationId)}`
  return hotelClient.request<CleaningTask[]>(`/limpieza/tareas${query}`)
}

export function fetchCleaningStaff(locationId: number): Promise<CleaningStaffMember[]> {
  return hotelClient.request<CleaningStaffMember[]>(
    `/limpieza/personal?locacion=${String(locationId)}`,
  )
}

export function assignCleaningTask(taskId: number, userId: number): Promise<CleaningTask> {
  return hotelClient.request<CleaningTask>(`/limpieza/tareas/${String(taskId)}/asignar`, {
    method: 'POST',
    body: { user_id: userId },
  })
}

/** The `pending` tasks of the employee's own location, the oldest first (HU-26). */
export function fetchPendingTasks(): Promise<CleaningTask[]> {
  return hotelClient.request<CleaningTask[]>('/limpieza/pendientes')
}

/** The employee's `assigned` and `in_progress` tasks and the ones they finished today (HU-26). */
export function fetchMyTasks(): Promise<CleaningTask[]> {
  return hotelClient.request<CleaningTask[]>('/limpieza/mis-tareas')
}

/** The API answers 409 `task_taken` when somebody took or was given the task first. */
export const TASK_TAKEN_CODE = 'task_taken'

export function takeCleaningTask(taskId: number): Promise<CleaningTask> {
  return hotelClient.request<CleaningTask>(`/limpieza/tareas/${String(taskId)}/tomar`, {
    method: 'POST',
  })
}
