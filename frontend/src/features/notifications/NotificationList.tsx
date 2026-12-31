import { Bell, ClipboardList, Sparkles, Wrench, type LucideIcon } from 'lucide-react'
import { Link } from 'react-router'

import { hotelSessionStore, useSession } from '../../shared/auth'
import { formatDateTime } from '../../shared/format'
import type { NotificationType, UserNotification } from './notifications-api'
import { useMarkNotificationRead } from './use-notifications'
import styles from './Notifications.module.css'

const ICONS: Partial<Record<string, LucideIcon>> = {
  task_assigned: ClipboardList,
  room_dirty: Sparkles,
  maintenance_reported: Wrench,
} satisfies Record<NotificationType, LucideIcon>

export interface NotificationListProps {
  notifications: readonly UserNotification[]
  /** After opening one, to close the panel that shows them. */
  onOpen?: () => void
}

/** The notices, the latest first. Opening one marks it as read and goes to its task, room or report. */
export function NotificationList({ notifications, onOpen }: NotificationListProps) {
  const timeZone = useSession(hotelSessionStore)?.user.hotel_timezone ?? 'America/Mexico_City'
  const markRead = useMarkNotificationRead()

  return (
    <ul className={styles.list} aria-label="Avisos">
      {notifications.map((notification) => {
        const Icon = ICONS[notification.type] ?? Bell
        const unread = notification.read_at === null
        return (
          <li key={notification.id}>
            <Link
              to={notification.path}
              className={styles.item}
              data-unread={unread}
              onClick={() => {
                if (unread) markRead.mutate(notification.id)
                onOpen?.()
              }}
            >
              <Icon size={20} aria-hidden="true" className={styles.icon} />
              <span className={styles.text}>
                <span className={styles.title}>{notification.title}</span>
                {notification.body && <span className={styles.body}>{notification.body}</span>}
                <span className={styles.meta}>
                  <time dateTime={notification.created_at}>
                    {formatDateTime(notification.created_at, timeZone)}
                  </time>
                  {' · '}
                  {/* In words, not only with the color. */}
                  <span className={styles.status}>{unread ? 'Sin leer' : 'Leída'}</span>
                </span>
              </span>
            </Link>
          </li>
        )
      })}
    </ul>
  )
}
