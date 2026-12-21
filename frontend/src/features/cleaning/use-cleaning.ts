import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'

import { ApiError } from '../../shared/api'
import { useToast } from '../../shared/design-system'
import { useFallbackPolling } from '../../shared/realtime'
import {
  cleaningQueryKeys,
  finishCleaningTask,
  startCleaningTask,
  fetchMyTask,
  fetchCleaningStaff,
  fetchCleaningTasks,
  fetchMyTasks,
  fetchPendingTasks,
  takeCleaningTask,
  TASK_TAKEN_CODE,
  type CleaningProgress,
  type CleaningTaskFilters,
} from './cleaning-api'

/**
 * The cleaning tasks under the given filters. The realtime channel invalidates them on
 * `cleaning_task.changed`; it only polls (every 30 s) while the channel is down.
 */
export function useCleaningTasks(filters: CleaningTaskFilters) {
  const refetchInterval = useFallbackPolling()
  return useQuery({
    queryKey: cleaningQueryKeys.tasks(filters),
    queryFn: () => fetchCleaningTasks(filters),
    refetchInterval,
    refetchOnWindowFocus: true,
  })
}

/** The employees a task of the location can be given to; only asked while `enabled` (the dialog is open). */
export function useCleaningStaff(locationId: number | null, enabled: boolean) {
  return useQuery({
    queryKey: cleaningQueryKeys.staff(locationId ?? 0),
    queryFn: () => fetchCleaningStaff(locationId ?? 0),
    enabled: enabled && locationId !== null,
  })
}

/** The current time, renewed every minute: the «hace X min» of the cards stays true on a screen left open. */
export function useNow(intervalMs = 60_000): number {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const timer = setInterval(() => {
      setNow(Date.now())
    }, intervalMs)
    return () => {
      clearInterval(timer)
    }
  }, [intervalMs])
  return now
}

/** The pending tasks of the employee's location. `cleaning_task.changed` refreshes them; it polls only while the channel is down. */
export function usePendingTasks() {
  const refetchInterval = useFallbackPolling()
  return useQuery({
    queryKey: cleaningQueryKeys.pending,
    queryFn: fetchPendingTasks,
    refetchInterval,
    refetchOnWindowFocus: true,
  })
}

/** The tasks of the signed-in employee, refreshed like the pending ones. */
export function useMyTasks() {
  const refetchInterval = useFallbackPolling()
  return useQuery({
    queryKey: cleaningQueryKeys.mine,
    queryFn: fetchMyTasks,
    refetchInterval,
    refetchOnWindowFocus: true,
  })
}

/**
 * «Tomar»: the employee takes a pending task. When somebody was faster (409 `task_taken`) it says so with the
 * API's message and refreshes, so the card disappears; any other failure asks to try again.
 */
export function useTakeCleaningTask() {
  const queryClient = useQueryClient()
  const { notify } = useToast()
  return useMutation({
    mutationFn: (taskId: number) => takeCleaningTask(taskId),
    onSuccess: (task) => {
      notify({
        title: 'Habitación tomada',
        description: `La habitación ${task.room.code} es tuya. La encuentras en «Mis tareas».`,
        tone: 'success',
      })
    },
    onError: (error) => {
      if (error instanceof ApiError && error.code === TASK_TAKEN_CODE) {
        notify({
          title: 'Ya no está disponible',
          description: error.message,
          tone: 'warning',
        })
        return
      }
      notify({
        title: 'No se pudo tomar la habitación',
        description: 'Inténtalo de nuevo en unos momentos.',
        tone: 'danger',
      })
    },
    // Whatever the result, the lists are asked again: a taken card leaves «Pendientes».
    onSettled: () => queryClient.invalidateQueries({ queryKey: cleaningQueryKeys.all }),
  })
}

/** One of my tasks, refreshed like the lists. A 404 (not mine, or gone) is not retried. */
export function useMyTask(taskId: number) {
  const refetchInterval = useFallbackPolling()
  return useQuery({
    queryKey: cleaningQueryKeys.myTask(taskId),
    queryFn: () => fetchMyTask(taskId),
    retry: (failures, error) =>
      !(error instanceof ApiError && error.status === 404) && failures < 2,
    refetchInterval,
    refetchOnWindowFocus: true,
  })
}

function useProgressMutation(
  action: (taskId: number) => Promise<CleaningProgress>,
  failureTitle: string,
) {
  const queryClient = useQueryClient()
  const { notify } = useToast()
  return useMutation({
    mutationFn: (taskId: number) => action(taskId),
    onError: (error) => {
      // The API says what is wrong (409: the task is not in the status the action needs); the lists refresh below.
      if (error instanceof ApiError && error.status === 409) {
        notify({
          title: failureTitle,
          description: error.message,
          tone: 'warning',
        })
        return
      }
      notify({
        title: failureTitle,
        description: 'Inténtalo de nuevo en unos momentos.',
        tone: 'danger',
      })
    },
    // Whatever the result, the lists and the detail are asked again.
    onSettled: () => queryClient.invalidateQueries({ queryKey: cleaningQueryKeys.all }),
  })
}

/** «Iniciar limpieza»: the task is `in_progress` and the room «En limpieza». */
export function useStartCleaningTask() {
  return useProgressMutation(startCleaningTask, 'No se pudo iniciar la limpieza')
}

/** «Terminar»: the task is `done` and the room «Disponible» (or «Fuera de servicio» if a report blocks it). */
export function useFinishCleaningTask() {
  return useProgressMutation(finishCleaningTask, 'No se pudo terminar la limpieza')
}
