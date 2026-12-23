import { ClipboardCheck } from 'lucide-react'

import { hotelSessionStore, useSession } from '../../shared/auth'
import { PageHeader, PageState } from '../../shared/design-system'
import { MyTaskCard } from './HousekeepingTaskCard'
import { useMyTasks } from './use-cleaning'
import styles from './Housekeeping.module.css'

const DEFAULT_TIME_ZONE = 'America/Mexico_City'

/**
 * `/mis-tareas`: what the employee has to clean (assigned and in progress) and what they finished today (HU-26).
 * It refreshes on `cleaning_task.changed`. Each card links to its detail and has the big
 * «Iniciar limpieza» / «Terminar» buttons (HU-27, `TASK_ACTIONS`).
 */
export function Component() {
  const session = useSession(hotelSessionStore)
  const tasks = useMyTasks()
  const items = tasks.data ?? []
  const timeZone = session?.user.hotel_timezone ?? DEFAULT_TIME_ZONE

  return (
    <>
      <PageHeader title="Mis tareas" description="Las habitaciones que tienes asignadas." />
      <PageState
        isLoading={tasks.isPending}
        isError={tasks.isError && tasks.data === undefined}
        errorMessage="No pudimos cargar tus tareas. Inténtalo de nuevo."
        onRetry={() => void tasks.refetch()}
        isEmpty={items.length === 0}
        empty={{
          icon: ClipboardCheck,
          title: 'No tienes tareas por ahora',
          description:
            'Toma una habitación desde «Pendientes» o espera a que recepción te asigne una.',
        }}
      >
        <ul className={styles.cards} aria-label="Mis tareas">
          {items.map((task) => (
            <li key={task.id}>
              <MyTaskCard task={task} timeZone={timeZone} />
            </li>
          ))}
        </ul>
      </PageState>
    </>
  )
}
