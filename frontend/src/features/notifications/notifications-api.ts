import { hotelClient } from '../../shared/auth'

export type NotificationType = 'task_assigned' | 'room_dirty' | 'maintenance_reported'

/** A notice of `GET /api/notificaciones`. Instants are ISO 8601 strings. */
export interface UserNotification {
  id: number
  type: NotificationType
  title: string
  body: string | null
  /** The screen it opens. The API decides it, so the push and the list agree. */
  path: string
  created_at: string
  read_at: string | null
}

export interface NotificationPage {
  items: UserNotification[]
  total: number
  page: number
  page_size: number
  /** Of all the notices of the user, not only of this page: the number of the bell. */
  unread_count: number
}

export const notificationQueryKeys = {
  // The root the realtime events invalidate (`NOTIFICATIONS_KEY`).
  all: ['notifications'] as const,
  // With the user: on a shared phone nobody sees the cached notices of the previous session.
  list: (userId: number | null, page: number, pageSize: number) =>
    ['notifications', userId, { page, pageSize }] as const,
}

export function fetchNotifications(page: number, pageSize: number): Promise<NotificationPage> {
  const search = new URLSearchParams({ page: String(page), page_size: String(pageSize) })
  return hotelClient.request<NotificationPage>(`/notificaciones?${search.toString()}`)
}

export function markNotificationRead(notificationId: number): Promise<void> {
  return hotelClient.request(`/notificaciones/${String(notificationId)}/leida`, { method: 'POST' })
}

export function markAllNotificationsRead(): Promise<void> {
  return hotelClient.request('/notificaciones/leidas', { method: 'POST' })
}
