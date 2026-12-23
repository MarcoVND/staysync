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
  // The detail of one of my tasks (HU-27).
  myTask: (taskId: number) => ['cleaning', 'task', taskId] as const,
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

/** The route of the detail of one of my tasks (HU-27), where the employee starts and finishes the cleaning. */
export function myTaskPath(taskId: number): string {
  return `/mis-tareas/${String(taskId)}`
}

/** The status the room is left in after a cleaning moves on (HU-27). */
export type CleaningRoomStatus = 'available' | 'occupied' | 'dirty' | 'cleaning' | 'out_of_service'

/** What «iniciar» and «terminar» answer: the task and the status the room was left in. */
export interface CleaningProgress extends CleaningTask {
  room_status: CleaningRoomStatus
}

/** The API answers 409 with this code when the task is not in the status the action needs (HU-27). */
export const INVALID_TRANSITION_CODE = 'cleaning_task_invalid_transition'

/** One of my tasks; 404 if it does not exist or somebody else has it. */
export function fetchMyTask(taskId: number): Promise<CleaningTask> {
  return hotelClient.request<CleaningTask>(`/limpieza/mis-tareas/${String(taskId)}`)
}

export function startCleaningTask(taskId: number): Promise<CleaningProgress> {
  return hotelClient.request<CleaningProgress>(`/limpieza/tareas/${String(taskId)}/iniciar`, {
    method: 'POST',
  })
}

export function finishCleaningTask(taskId: number): Promise<CleaningProgress> {
  return hotelClient.request<CleaningProgress>(`/limpieza/tareas/${String(taskId)}/terminar`, {
    method: 'POST',
  })
}
