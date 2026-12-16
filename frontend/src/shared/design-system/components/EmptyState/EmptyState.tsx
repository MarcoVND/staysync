import type { LucideIcon } from 'lucide-react'
import type { ReactNode } from 'react'

import styles from './EmptyState.module.css'

export interface EmptyStateProps {
  title: string
  description?: string
  icon?: LucideIcon
  /** Next step for the user: usually a Button. */
  action?: ReactNode
}

/** Nothing to show yet: say why and what to do next. */
export function EmptyState({ title, description, icon: Icon, action }: EmptyStateProps) {
  return (
    <div className={styles.emptyState}>
      {Icon && (
        <span className={styles.icon}>
          <Icon size={28} aria-hidden="true" />
        </span>
      )}
      <h2 className={styles.title}>{title}</h2>
      {description && <p className={styles.description}>{description}</p>}
      {action && <div className={styles.action}>{action}</div>}
    </div>
  )
}
