import { Bell } from 'lucide-react'
import type { ComponentProps } from 'react'

import styles from './NotificationBell.module.css'

export interface NotificationBellProps extends Omit<ComponentProps<'button'>, 'children'> {
  unreadCount: number
}

const MAX_VISIBLE_COUNT = 99

function accessibleName(unreadCount: number): string {
  if (unreadCount === 0) return 'Notificaciones'
  return `Notificaciones, ${unreadCount} sin leer`
}

/** Bell with the unread count; the count is in the accessible name, not only in the badge. */
export function NotificationBell({ unreadCount, ...rest }: NotificationBellProps) {
  const visibleCount = unreadCount > MAX_VISIBLE_COUNT ? `${MAX_VISIBLE_COUNT}+` : String(unreadCount)
  return (
    <button type="button" className={styles.bell} aria-label={accessibleName(unreadCount)} {...rest}>
      <Bell size={20} aria-hidden="true" />
      {unreadCount > 0 && (
        <span className={styles.badge} aria-hidden="true">
          {visibleCount}
        </span>
      )}
    </button>
  )
}
