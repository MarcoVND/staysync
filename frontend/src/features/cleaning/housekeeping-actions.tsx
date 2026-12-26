import type { ReactNode } from 'react'

import { ButtonLink } from '../../shared/design-system'
import { reportFailurePath } from '../maintenance/maintenance-paths'
import type { CleaningProgress, CleaningTask } from './cleaning-api'
import { FinishCleaningButton, StartCleaningButton } from './CleaningProgressButtons'
import styles from './Housekeeping.module.css'

/** What an action of a task of «Mis tareas» (card or detail) needs to decide whether it applies. */
export interface TaskActionContext {
  task: CleaningTask
  /** The detail asks to hear when the cleaning moved on, to show its confirmation; the cards do not. */
  onDone?: (progress: CleaningProgress) => void
}

/**
 * An action of a task of «Mis tareas». `render` returns what to show, or `null` when the action does not
 * apply to this task: a card never shows a button that cannot do anything.
 */
export interface TaskAction {
  id: string
  render: (context: TaskActionContext) => ReactNode
}

const START_CLEANING: TaskAction = {
  id: 'start-cleaning',
  render: ({ task, onDone }) =>
    task.status === 'assigned' ? <StartCleaningButton task={task} onDone={onDone} /> : null,
}

const FINISH_CLEANING: TaskAction = {
  id: 'finish-cleaning',
  render: ({ task, onDone }) =>
    task.status === 'in_progress' ? <FinishCleaningButton task={task} onDone={onDone} /> : null,
}

/** The main actions at the bottom of the cards of «Mis tareas» (HU-27), in order. */
export const TASK_ACTIONS: readonly TaskAction[] = [START_CLEANING, FINISH_CLEANING]

/** «Reportar falla» with the room of the task already chosen (HU-28). A task that is over has no actions. */
const REPORT_FAILURE: TaskAction = {
  id: 'report-failure',
  render: ({ task }) =>
    task.status === 'done' ? null : (
      <ButtonLink
        to={reportFailurePath(task.room.id)}
        variant="secondary"
        size="lg"
        className={styles.wideLink}
      >
        Reportar falla
      </ButtonLink>
    ),
}

/** The secondary actions of the detail of a task, under the main button. */
export const TASK_SECONDARY_ACTIONS: readonly TaskAction[] = [REPORT_FAILURE]
