import { Bell } from 'lucide-react'
import type { ComponentProps } from 'react'

import { visibleCount } from './unread-count'
import styles from './NotificationBell.module.css'

export interface NotificationBellProps extends Omit<ComponentProps<'button'>, 'children'> {
  unreadCount: number
}

function accessibleName(unreadCount: number): string {
  if (unreadCount === 0) return 'Notificaciones'
  return `Notificaciones, ${unreadCount} sin leer`
}

/** Bell with the unread count; the count is in the accessible name, not only in the badge. */
export function NotificationBell({ unreadCount, ...rest }: NotificationBellProps) {
  return (
    <button type="button" className={styles.bell} aria-label={accessibleName(unreadCount)} {...rest}>
      <Bell size={20} aria-hidden="true" />
      {unreadCount > 0 && (
        <span className={styles.badge} aria-hidden="true">
          {visibleCount(unreadCount)}
        </span>
      )}
    </button>
  )
}
