import type { NotificationPage, UserNotification } from './notifications-api'

export function userNotification(changes: Partial<UserNotification> = {}): UserNotification {
  return {
    id: 7,
    type: 'maintenance_reported',
    title: 'Falla reportada',
    body: 'Habitación 101: la regadera gotea',
    path: '/mantenimiento/4',
    created_at: '2026-03-01T15:00:00Z',
    read_at: null,
    ...changes,
  }
}

export function notificationPage(changes: Partial<NotificationPage> = {}): NotificationPage {
  const items = changes.items ?? [userNotification()]
  return { items, total: items.length, page: 1, page_size: 10, unread_count: 3, ...changes }
}
