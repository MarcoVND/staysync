import type { ReactNode } from 'react'

import type { CleaningTask } from './cleaning-api'

/** What an action of a card of «Mis tareas» needs to decide whether it applies. */
export interface TaskActionContext {
  task: CleaningTask
}

/**
 * An action at the bottom of a card of «Mis tareas». `render` returns what to show, or `null` when the
 * action does not apply to this task: a card never shows a button that cannot do anything.
 */
export interface TaskAction {
  id: string
  render: (context: TaskActionContext) => ReactNode
}

/**
 * The actions of the cards of «Mis tareas», in order. EXTENSION POINT (HU-27): «Iniciar limpieza» (for an
 * `assigned` task) and «Terminar» (for an `in_progress` one) are added here; the card and its tests do not change.
 */
export const TASK_ACTIONS: readonly TaskAction[] = []
