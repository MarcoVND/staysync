import { Sparkles } from 'lucide-react'

import { PageHeader, PageState } from '../../shared/design-system'
import { PendingTaskCard } from './HousekeepingTaskCard'
import { usePendingTasks, useNow, useTakeCleaningTask } from './use-cleaning'
import styles from './Housekeeping.module.css'

/**
 * `/pendientes`: the rooms of the employee's location waiting for cleaning, the oldest first (HU-26). «Tomar»
 * makes one theirs; if somebody was faster the app says so and the card leaves the list. It refreshes on
 * `cleaning_task.changed`. Built for the phone: big cards, big buttons.
 */
export function Component() {
  const tasks = usePendingTasks()
  const take = useTakeCleaningTask()
  const now = useNow()
  const items = tasks.data ?? []

  return (
    <>
      <PageHeader
        title="Pendientes"
        description="Habitaciones de tu locación que esperan limpieza."
      />
      <PageState
        isLoading={tasks.isPending}
        // A failed refresh keeps showing the last data it has.
        isError={tasks.isError && tasks.data === undefined}
        errorMessage="No pudimos cargar las habitaciones pendientes. Inténtalo de nuevo."
        onRetry={() => void tasks.refetch()}
        isEmpty={items.length === 0}
        empty={{
          icon: Sparkles,
          title: 'No hay habitaciones pendientes en tu locación',
          description: 'Cuando una habitación quede sucia te avisamos aquí.',
        }}
      >
        <ul className={styles.cards} aria-label="Habitaciones pendientes">
          {items.map((task) => (
            <li key={task.id}>
              <PendingTaskCard
                task={task}
                now={now}
                takingTaskId={take.isPending ? take.variables : null}
                onTake={(chosen) => {
                  take.mutate(chosen.id)
                }}
              />
            </li>
          ))}
        </ul>
      </PageState>
    </>
  )
}
