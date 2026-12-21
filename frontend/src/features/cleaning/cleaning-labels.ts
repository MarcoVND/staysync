import type { CleaningProgress, CleaningTask, CleaningTaskStatus } from './cleaning-api'

/** The columns of the screen, in the order of the work: what waits, what is given, what is being done, what is over. */
export const CLEANING_COLUMNS: readonly {
  status: CleaningTaskStatus
  title: string
  empty: string
}[] = [
  {
    status: 'pending',
    title: 'Pendientes',
    empty: 'No hay tareas sin asignar.',
  },
  { status: 'assigned', title: 'Asignadas', empty: 'No hay tareas asignadas.' },
  {
    status: 'in_progress',
    title: 'En limpieza',
    empty: 'Nadie está limpiando ahora.',
  },
  {
    status: 'done',
    title: 'Terminadas hoy',
    empty: 'Aún no se termina ninguna limpieza hoy.',
  },
]

const MINUTE_MS = 60_000
const HOUR_MINUTES = 60
const DAY_MINUTES = 24 * HOUR_MINUTES

/** How long ago: «hace un momento», «hace 25 min», «hace 2 h 10 min», «hace 3 días». */
export function formatElapsed(since: string, now: number): string {
  const minutes = Math.max(0, Math.floor((now - new Date(since).getTime()) / MINUTE_MS))
  if (minutes < 1) return 'hace un momento'
  if (minutes < HOUR_MINUTES) return `hace ${String(minutes)} min`
  if (minutes < DAY_MINUTES) {
    const hours = Math.floor(minutes / HOUR_MINUTES)
    const rest = minutes % HOUR_MINUTES
    return rest === 0 ? `hace ${String(hours)} h` : `hace ${String(hours)} h ${String(rest)} min`
  }
  const days = Math.floor(minutes / DAY_MINUTES)
  return days === 1 ? 'hace 1 día' : `hace ${String(days)} días`
}

/** Who assigned the task, in words; a responsible without who assigned means the employee took it. */
export function assignedByText(task: CleaningTask): string | null {
  if (task.assignee === null) return null
  return task.assigned_by?.full_name ?? 'La tomó el empleado'
}

/** The tasks of each column, in the order the API sends them (oldest first). */
export function groupByStatus(
  tasks: readonly CleaningTask[],
): Record<CleaningTaskStatus, CleaningTask[]> {
  const columns: Record<CleaningTaskStatus, CleaningTask[]> = {
    pending: [],
    assigned: [],
    in_progress: [],
    done: [],
  }
  for (const task of tasks) columns[task.status].push(task)
  return columns
}

/** Only a pending task is given and an assigned one is reassigned; the rest are the employee's or over. */
export function canAssign(status: CleaningTaskStatus): boolean {
  return status === 'pending' || status === 'assigned'
}

/** Every task is born in a check-out (HU-20), so the kind of cleaning is always the same for now. */
export const TASK_KIND_LABEL = 'Limpieza de salida'

export const TASK_STATUS_LABELS: Record<CleaningTaskStatus, string> = {
  pending: 'Pendiente',
  assigned: 'Asignada',
  in_progress: 'En limpieza',
  done: 'Terminada',
}

/** Who gave the employee the task, in words: «La tomaste tú» when they took it themselves. */
export function assignedByMeText(task: CleaningTask): string {
  return task.assigned_by?.full_name ?? 'La tomaste tú'
}

export interface FinishedMessage {
  title: string
  description: string
}

/** The confirmation after finishing: the room is ready, or it stayed «Fuera de servicio» because of an open report. */
export function finishedMessage(progress: CleaningProgress): FinishedMessage {
  const code = progress.room.code
  if (progress.room_status === 'out_of_service') {
    return {
      title: `Habitación ${code} quedó Fuera de servicio por un reporte abierto`,
      description:
        'Recepción ya lo sabe: no se podrá usar hasta que mantenimiento cierre el reporte.',
    }
  }
  return {
    title: `Habitación ${code} lista`,
    description: 'Recepción ya la ve como Disponible.',
  }
}
