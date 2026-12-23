import { Link } from 'react-router'

import { Button, classNames } from '../../shared/design-system'
import { formatTime } from '../../shared/format'
import { myTaskPath, type CleaningTask } from './cleaning-api'
import {
  assignedByMeText,
  formatElapsed,
  TASK_KIND_LABEL,
  TASK_STATUS_LABELS,
} from './cleaning-labels'
import { TASK_ACTIONS } from './housekeeping-actions'
import styles from './Housekeeping.module.css'

function Fact({ label, children }: { label: string; children: string }) {
  return (
    <>
      <dt>{label}</dt>
      <dd>{children}</dd>
    </>
  )
}

export interface PendingTaskCardProps {
  task: CleaningTask
  /** The current time (renewed every minute by the page). */
  now: number
  onTake: (task: CleaningTask) => void
  /** The task being taken now: its button waits and the others stay enabled. */
  takingTaskId: number | null
}

/** A pending task: the room, the kind of cleaning, how long it waits and a big «Tomar» at the reach of the thumb. */
export function PendingTaskCard({ task, now, onTake, takingTaskId }: PendingTaskCardProps) {
  return (
    <article className={styles.card} aria-label={`Habitación ${task.room.code}`}>
      <header className={styles.cardHeader}>
        <span className={styles.code}>{task.room.code}</span>
        <span className={styles.kind}>{TASK_KIND_LABEL}</span>
      </header>
      <p className={styles.waiting}>Pendiente {formatElapsed(task.created_at, now)}</p>
      <div className={styles.actions}>
        <Button
          size="lg"
          fullWidth
          requiresConnection
          loading={takingTaskId === task.id}
          aria-label={`Tomar habitación ${task.room.code}`}
          onClick={() => {
            onTake(task)
          }}
        >
          Tomar
        </Button>
      </div>
    </article>
  )
}

export interface MyTaskCardProps {
  task: CleaningTask
  /** The hotel's time zone: the hour of the assignment is written in it. */
  timeZone: string
}

/** One of my tasks: the room (a link to its detail), the kind, who gave it and when, plus the actions of `TASK_ACTIONS` (HU-27). */
export function MyTaskCard({ task, timeZone }: MyTaskCardProps) {
  const actions = TASK_ACTIONS.map((action) => ({
    id: action.id,
    content: action.render({ task }),
  })).filter((action) => action.content !== null)
  return (
    <article
      className={classNames(styles.card, task.status === 'done' && styles.cardDone)}
      aria-label={`Habitación ${task.room.code}`}
    >
      <header className={styles.cardHeader}>
        <Link
          to={myTaskPath(task.id)}
          className={classNames(styles.code, styles.detailLink)}
          aria-label={`Ver detalle de la habitación ${task.room.code}`}
        >
          {task.room.code}
        </Link>
        <span className={styles.kind}>{TASK_KIND_LABEL}</span>
        <span className={styles.status} data-status={task.status}>
          {TASK_STATUS_LABELS[task.status]}
        </span>
      </header>
      <dl className={styles.facts}>
        <Fact label="Asignada por">{assignedByMeText(task)}</Fact>
        {task.assigned_at !== null && (
          <Fact label="Hora de asignación">{formatTime(task.assigned_at, timeZone)}</Fact>
        )}
        {task.started_at !== null && (
          <Fact label="Inicio">{formatTime(task.started_at, timeZone)}</Fact>
        )}
        {task.finished_at !== null && (
          <Fact label="Terminada a las">{formatTime(task.finished_at, timeZone)}</Fact>
        )}
      </dl>
      {actions.length > 0 && (
        <div className={styles.actions}>
          {actions.map((action) => (
            <div key={action.id}>{action.content}</div>
          ))}
        </div>
      )}
    </article>
  )
}
