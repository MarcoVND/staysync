import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { hotelSessionStore, useSession } from '../../shared/auth'
import { useToast } from '../../shared/design-system'
import { useFallbackPolling } from '../../shared/realtime'
import {
  fetchNotifications,
  markAllNotificationsRead,
  markNotificationRead,
  notificationQueryKeys,
} from './notifications-api'

export const PAGE_SIZE_OPTIONS = [10, 25, 50] as const
export const DEFAULT_PAGE_SIZE = PAGE_SIZE_OPTIONS[0]

/** A page of the notices of the user. `notification.created` refreshes it; it polls while the channel is down. */
export function useNotifications(page: number, pageSize: number) {
  const userId = useSession(hotelSessionStore)?.user.id ?? null
  const refetchInterval = useFallbackPolling()
  return useQuery({
    queryKey: notificationQueryKeys.list(userId, page, pageSize),
    queryFn: () => fetchNotifications(page, pageSize),
    placeholderData: keepPreviousData,
    refetchInterval,
    refetchOnWindowFocus: true,
  })
}

/** The latest notices and the unread count: the bell shares the request with the first page of the list. */
export function useLatestNotifications() {
  return useNotifications(1, DEFAULT_PAGE_SIZE)
}

/** Marks a notice as read when it is opened. If it fails it stays unread: the person is already on its screen. */
export function useMarkNotificationRead() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: markNotificationRead,
    onSettled: () => queryClient.invalidateQueries({ queryKey: notificationQueryKeys.all }),
  })
}

export function useMarkAllNotificationsRead() {
  const queryClient = useQueryClient()
  const { notify } = useToast()
  return useMutation({
    mutationFn: markAllNotificationsRead,
    onError: () => {
      notify({
        title: 'No se pudieron marcar como leídas',
        description: 'Inténtalo de nuevo en unos momentos.',
        tone: 'danger',
      })
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey: notificationQueryKeys.all }),
  })
}
