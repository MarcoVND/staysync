import type { ReactNode } from 'react'

import type { NavigationItem } from '../menu-config'
import { BottomBar } from '../parts/BottomBar'
import { SideNav } from '../parts/SideNav'
import { MAIN_CONTENT_ID, SkipLink } from '../parts/SkipLink'
import styles from './StaffShell.module.css'

export interface StaffShellProps {
  /** Side navigation on desktop, bottom bar on a phone. */
  navigation: 'sidebar' | 'bottom-bar'
  menuItems: readonly NavigationItem[]
  /** Name of the app over the side navigation. */
  brand?: string
  hotelName: string
  /** Top bar slots: each one is a small component with its own props. */
  locationSelector: ReactNode
  cashShift: ReactNode
  notifications: ReactNode
  userMenu: ReactNode
  children: ReactNode
}

/** Presentational frame of manager and receptionist screens. StaffLayout fills it with real data. */
export function StaffShell({
  navigation,
  menuItems,
  brand,
  hotelName,
  locationSelector,
  cashShift,
  notifications,
  userMenu,
  children,
}: StaffShellProps) {
  return (
    <div className={styles.shell} data-navigation={navigation}>
      <SkipLink />
      <div className={styles.navigation}>
        {navigation === 'sidebar' ? <SideNav items={menuItems} brand={brand} /> : <BottomBar items={menuItems} />}
      </div>
      <header className={styles.topBar}>
        <p className={styles.hotelName} title={hotelName}>
          {hotelName}
        </p>
        {locationSelector && <div className={styles.location}>{locationSelector}</div>}
        {cashShift && <div className={styles.cashShift}>{cashShift}</div>}
        <div className={styles.account}>
          {notifications}
          {userMenu}
        </div>
      </header>
      <main id={MAIN_CONTENT_ID} className={styles.content} tabIndex={-1}>
        {children}
      </main>
    </div>
  )
}
