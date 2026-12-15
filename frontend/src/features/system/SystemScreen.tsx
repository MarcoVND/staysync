import type { LucideIcon } from 'lucide-react'
import type { ReactNode } from 'react'

import styles from './SystemScreen.module.css'

export interface SystemScreenProps {
  /** Short code shown above the title («403», «404»…), when there is one. */
  code?: string
  icon: LucideIcon
  /** The h1 of the screen. */
  title: string
  description: string
  actions: ReactNode
}

/** Shared look of the system screens: no permission, not found, offline and unexpected error. */
export function SystemScreen({ code, icon: Icon, title, description, actions }: SystemScreenProps) {
  return (
    <section className={styles.screen}>
      <span className={styles.icon}>
        <Icon size={32} aria-hidden="true" />
      </span>
      {code && <span className={styles.code}>{code}</span>}
      <h1 className={styles.title}>{title}</h1>
      <p className={styles.description}>{description}</p>
      <div className={styles.actions}>{actions}</div>
    </section>
  )
}
