import { MapPin } from 'lucide-react'
import type { ReactNode } from 'react'

import type { MenuItem } from '../menu-config'
import { BottomBar } from '../parts/BottomBar'
import { MAIN_CONTENT_ID, SkipLink } from '../parts/SkipLink'
import styles from './HousekeepingShell.module.css'

export interface HousekeepingShellProps {
  menuItems: readonly MenuItem[]
  /** Name of the user's location; null while unknown. */
  locationName: string | null
  userMenu: ReactNode
  children: ReactNode
}

/** Mobile-first frame of the cleaning staff: location in the header, four big tabs at the bottom. */
export function HousekeepingShell({ menuItems, locationName, userMenu, children }: HousekeepingShellProps) {
  return (
    <div className={styles.shell}>
      <SkipLink />
      <header className={styles.header}>
        <p className={styles.location}>
          <MapPin size={20} aria-hidden="true" />
          <span>{locationName ?? 'Sin locación asignada'}</span>
        </p>
        {userMenu}
      </header>
      <main id={MAIN_CONTENT_ID} className={styles.content} tabIndex={-1}>
        {children}
      </main>
      <BottomBar items={menuItems} size="lg" />
    </div>
  )
}
