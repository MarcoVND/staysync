import { Button } from '../../shared/design-system'
import { formatTime } from '../../shared/format'
import { assignedByText, canAssign, formatElapsed } from './cleaning-labels'
import type { CleaningTask } from './cleaning-api'
import styles from './Cleaning.module.css'

export interface CleaningTaskCardProps {
  task: CleaningTask
  /** The hotel's time zone: the hours of the work are written in it. */
  timeZone: string
  /** The current time (renewed every minute by the page). */
  now: number
  /** Whether the user may assign (the front desk); the button does not show otherwise. */
  canAssign: boolean
  onAssign: (task: CleaningTask) => void
}

function Fact({ label, children }: { label: string; children: string }) {
  return (
    <>
      <dt>{label}</dt>
      <dd>{children}</dd>
    </>
  )
}

/** One task: the room and where it is, how long ago it was created, who has it, who gave it and its hours. */
export function CleaningTaskCard({
  task,
  timeZone,
  now,
  canAssign: userCanAssign,
  onAssign,
}: CleaningTaskCardProps) {
  const assignedBy = assignedByText(task)
  return (
    <article
      className={styles.card}
      aria-label={`Habitación ${task.room.code}, ${task.room.location_name}`}
    >
      <header className={styles.cardHeader}>
        <span className={styles.code}>{task.room.code}</span>
        <span className={styles.location}>{task.room.location_name}</span>
      </header>
      <dl className={styles.facts}>
        <Fact label="Creada">{formatElapsed(task.created_at, now)}</Fact>
        <Fact label="Asignada a">{task.assignee?.full_name ?? 'Sin asignar'}</Fact>
        {assignedBy !== null && <Fact label="Asignada por">{assignedBy}</Fact>}
        {task.started_at !== null && (
          <Fact label="Inicio">{formatTime(task.started_at, timeZone)}</Fact>
        )}
        {task.finished_at !== null && (
          <Fact label="Fin">{formatTime(task.finished_at, timeZone)}</Fact>
        )}
      </dl>
      {userCanAssign && canAssign(task.status) && (
        <Button
          variant="secondary"
          aria-label={`${task.status === 'pending' ? 'Asignar' : 'Reasignar'} habitación ${task.room.code}`}
          onClick={() => {
            onAssign(task)
          }}
        >
          {task.status === 'pending' ? 'Asignar' : 'Reasignar'}
        </Button>
      )}
    </article>
  )
}
