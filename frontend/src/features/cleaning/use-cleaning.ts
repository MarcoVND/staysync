import { useQuery } from '@tanstack/react-query'
import { useEffect, useState } from 'react'

import { useFallbackPolling } from '../../shared/realtime'
import {
  cleaningQueryKeys,
  fetchCleaningStaff,
  fetchCleaningTasks,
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
