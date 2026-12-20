import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'

import { hotelSessionStore, useCan, useSession } from '../../shared/auth'
import { FormField, PageHeader, PageState, Select } from '../../shared/design-system'
import { fetchActiveLocations } from '../availability/availability-api'
import { AssignCleaningDialog, type AssignableTask } from './AssignCleaningDialog'
import { CleaningTaskCard } from './CleaningTaskCard'
import { CLEANING_COLUMNS, groupByStatus } from './cleaning-labels'
import { useCleaningFilters } from './cleaning-filters'
import type { CleaningTask } from './cleaning-api'
import { useCleaningTasks, useNow } from './use-cleaning'
import styles from './Cleaning.module.css'

const DEFAULT_TIME_ZONE = 'America/Mexico_City'

function assignableOf(task: CleaningTask): AssignableTask {
  return {
    id: task.id,
    roomCode: task.room.code,
    locationId: task.room.location_id,
    locationName: task.room.location_name,
    assigneeId: task.assignee?.id ?? null,
  }
}

/**
 * `/limpieza`: the cleaning work of the day in four columns (HU-25): Pendientes, Asignadas, En limpieza and
 * Terminadas hoy (the day of the hotel's time zone), with a filter by location. On a phone the columns are
 * stacked sections. Reception gives and reassigns tasks from here; it refreshes on `cleaning_task.changed`.
 */
export function Component() {
  const session = useSession(hotelSessionStore)
  const can = useCan()
  const { filters, setLocation } = useCleaningFilters()
  const tasks = useCleaningTasks(filters)
  const locations = useQuery({
    queryKey: ['locations', 'active'],
    queryFn: fetchActiveLocations,
  })
  const now = useNow()
  const [taskToAssign, setTaskToAssign] = useState<AssignableTask | null>(null)

  const timeZone = session?.user.hotel_timezone ?? DEFAULT_TIME_ZONE
  const columns = groupByStatus(tasks.data ?? [])
  const locationOptions = [
    { value: '', label: 'Todas las locaciones' },
    ...(locations.data ?? []).map((location) => ({
      value: String(location.id),
      label: location.name,
    })),
  ]

  return (
    <>
      <PageHeader
        title="Limpieza"
        description="Las habitaciones que esperan limpieza y quién las atiende."
      />
      <form
        className={styles.toolbar}
        aria-label="Filtros de limpieza"
        onSubmit={(event) => {
          event.preventDefault()
        }}
      >
        <FormField label="Locación">
          <Select
            options={locationOptions}
            value={filters.locationId === null ? '' : String(filters.locationId)}
            onChange={(event) => {
              setLocation(event.target.value === '' ? null : Number(event.target.value))
            }}
          />
        </FormField>
      </form>
      <PageState
        isLoading={tasks.isPending}
        // A failed refresh keeps showing the last data it has.
        isError={tasks.isError && tasks.data === undefined}
        errorMessage="No pudimos cargar las tareas de limpieza. Inténtalo de nuevo."
        onRetry={() => void tasks.refetch()}
      >
        <div className={styles.columns}>
          {CLEANING_COLUMNS.map((column) => {
            const items = columns[column.status]
            const headingId = `cleaning-column-${column.status}`
            return (
              <section key={column.status} className={styles.column} aria-labelledby={headingId}>
                <h2 id={headingId} className={styles.columnTitle}>
                  {column.title}
                  <span className={styles.count} aria-label={`${String(items.length)} tareas`}>
                    {items.length}
                  </span>
                </h2>
                {items.length === 0 ? (
                  <p className={styles.muted}>{column.empty}</p>
                ) : (
                  <ul className={styles.cards}>
                    {items.map((task) => (
                      <li key={task.id}>
                        <CleaningTaskCard
                          task={task}
                          timeZone={timeZone}
                          now={now}
                          canAssign={can('front_desk')}
                          onAssign={(chosen) => {
                            setTaskToAssign(assignableOf(chosen))
                          }}
                        />
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            )
          })}
        </div>
      </PageState>
      <AssignCleaningDialog
        task={taskToAssign}
        onClose={() => {
          setTaskToAssign(null)
        }}
      />
    </>
  )
}
