import { ArrowLeft, ClipboardX } from 'lucide-react'
import { useState } from 'react'
import { Link, useParams } from 'react-router'

import { ApiError } from '../../shared/api'
import { hotelSessionStore, useSession } from '../../shared/auth'
import { ButtonLink, PageHeader, PageState } from '../../shared/design-system'
import { formatTime } from '../../shared/format'
import { type CleaningProgress } from './cleaning-api'
import {
  assignedByMeText,
  finishedMessage,
  TASK_KIND_LABEL,
  TASK_STATUS_LABELS,
} from './cleaning-labels'
import { TASK_ACTIONS, TASK_SECONDARY_ACTIONS } from './housekeeping-actions'
import { useMyTask } from './use-cleaning'
import styles from './Housekeeping.module.css'

const DEFAULT_TIME_ZONE = 'America/Mexico_City'
const NOT_FOUND = 404

function Fact({ label, children }: { label: string; children: string }) {
  return (
    <>
      <dt>{label}</dt>
      <dd>{children}</dd>
    </>
  )
}

/**
 * `/mis-tareas/:id`: the detail of one of my tasks, made for a phone (HU-27). The room, the location, the
 * kind, the status, who gave it and the hours (assignment, start, end), and at the bottom, at the reach of the
 * thumb, the big button of the moment: «Iniciar limpieza» when the task is assigned, «Terminar» when it is
 * being cleaned. When it ends, a confirmation says if the room is ready or stayed out of service.
 * It refreshes on `cleaning_task.changed`. The secondary actions (`TASK_SECONDARY_ACTIONS`) go under it: «Reportar falla» (HU-28).
 */
export function Component() {
  const taskId = Number(useParams().id)
  const session = useSession(hotelSessionStore)
  const query = useMyTask(taskId)
  const [finished, setFinished] = useState<CleaningProgress | null>(null)
  const timeZone = session?.user.hotel_timezone ?? DEFAULT_TIME_ZONE
  const task = query.data
  const notMine = query.error instanceof ApiError && query.error.status === NOT_FOUND

  return (
    <>
      <PageHeader
        title={task ? `Habitación ${task.room.code}` : 'Tarea de limpieza'}
        description={task ? `${task.room.location_name} · ${TASK_KIND_LABEL}` : undefined}
        actions={
          <ButtonLink to="/mis-tareas" variant="ghost" size="lg">
            <ArrowLeft size={18} aria-hidden="true" /> Mis tareas
          </ButtonLink>
        }
      />
      <PageState
        isLoading={query.isPending}
        isError={query.isError && !notMine && task === undefined}
        errorMessage="No pudimos cargar la tarea. Inténtalo de nuevo."
        onRetry={() => void query.refetch()}
        isEmpty={notMine || task === undefined}
        empty={{
          icon: ClipboardX,
          title: 'No encontramos esta tarea',
          description: 'No existe o no es tuya. Revisa tu lista en «Mis tareas».',
          action: (
            <Link to="/mis-tareas" className={styles.detailLink}>
              Ir a Mis tareas
            </Link>
          ),
        }}
      >
        {task && (
          <section
            className={styles.detail}
            aria-label={`Tarea de la habitación ${task.room.code}`}
          >
            {finished && (
              <div
                className={styles.confirmation}
                role="status"
                data-blocked={finished.room_status === 'out_of_service'}
              >
                <p className={styles.confirmationTitle}>{finishedMessage(finished).title}</p>
                <p className={styles.confirmationText}>{finishedMessage(finished).description}</p>
              </div>
            )}
            <div className={styles.card}>
              <header className={styles.cardHeader}>
                <span className={styles.code}>{task.room.code}</span>
                <span className={styles.status} data-status={task.status}>
                  {TASK_STATUS_LABELS[task.status]}
                </span>
              </header>
              <dl className={styles.facts}>
                <Fact label="Locación">{task.room.location_name}</Fact>
                <Fact label="Tipo">{TASK_KIND_LABEL}</Fact>
                <Fact label="Asignada por">{assignedByMeText(task)}</Fact>
                {task.assigned_at !== null && (
                  <Fact label="Hora de asignación">{formatTime(task.assigned_at, timeZone)}</Fact>
                )}
                {task.started_at !== null && (
                  <Fact label="Hora de inicio">{formatTime(task.started_at, timeZone)}</Fact>
                )}
                {task.finished_at !== null && (
                  <Fact label="Hora de fin">{formatTime(task.finished_at, timeZone)}</Fact>
                )}
              </dl>
            </div>
            <ThumbZone
              task={task}
              onDone={(progress) => {
                if (progress.status === 'done') setFinished(progress)
              }}
            />
          </section>
        )}
      </PageState>
    </>
  )
}

function ThumbZone({
  task,
  onDone,
}: {
  task: NonNullable<ReturnType<typeof useMyTask>['data']>
  onDone: (progress: CleaningProgress) => void
}) {
  const render = (actions: typeof TASK_ACTIONS) =>
    actions
      .map((action) => ({
        id: action.id,
        content: action.render({ task, onDone }),
      }))
      .filter((action) => action.content !== null)
  const main = render(TASK_ACTIONS)
  const secondary = render(TASK_SECONDARY_ACTIONS)
  if (main.length === 0 && secondary.length === 0) return null
  return (
    <div className={styles.thumbZone}>
      {[...main, ...secondary].map((action) => (
        <div key={action.id}>{action.content}</div>
      ))}
    </div>
  )
}
