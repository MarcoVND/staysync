import type { ReactNode } from 'react'

import styles from './StandalonePage.module.css'

/** Page without the private layout (login, password recovery): brand, then a centered column. */
export function StandalonePage({ children }: { children: ReactNode }) {
  return (
    <main className={styles.page}>
      <div className={styles.column}>
        <p className={styles.brand}>StaySync</p>
        {children}
      </div>
    </main>
  )
}
