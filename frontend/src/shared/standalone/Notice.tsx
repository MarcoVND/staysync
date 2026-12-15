import type { LucideIcon } from 'lucide-react'
import type { ReactNode } from 'react'

import { classNames } from '../design-system'
import styles from './Notice.module.css'

export interface NoticeProps {
  icon: LucideIcon
  tone?: 'warning' | 'danger' | 'success'
  /** `alert` interrupts the screen reader (errors); `status` waits for it (confirmations). */
  role?: 'alert' | 'status'
  title?: string
  children?: ReactNode
}

/** Message box of the standalone pages: the icon repeats the tone, so color is never the only cue. */
export function Notice({ icon: Icon, tone = 'warning', role = 'alert', title, children }: NoticeProps) {
  return (
    <div role={role} className={classNames(styles.notice, tone !== 'warning' && styles[tone])}>
      <Icon size={20} aria-hidden="true" className={styles.icon} />
      <div>
        {title && <p className={styles.title}>{title}</p>}
        {children}
      </div>
    </div>
  )
}
