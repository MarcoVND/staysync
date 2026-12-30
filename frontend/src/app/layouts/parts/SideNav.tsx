import { KeyRound } from 'lucide-react'
import { NavLink } from 'react-router'

import type { NavigationItem } from '../menu-config'
import styles from './SideNav.module.css'

export interface SideNavProps {
  items: readonly NavigationItem[]
  /** Name of the app over the menu. */
  brand?: string
}

/** Desktop navigation. The active module carries a brass tick next to its icon. */
export function SideNav({ items, brand = 'StaySync' }: SideNavProps) {
  return (
    <nav aria-label="Navegación principal" className={styles.nav}>
      <div className={styles.brand}>
        <KeyRound size={20} aria-hidden="true" />
        <span>{brand}</span>
      </div>
      <ul className={styles.list}>
        {items.map(({ id, label, path, icon: Icon }) => (
          <li key={id}>
            <NavLink
              to={path}
              end={path === '/'}
              className={({ isActive }) => `${styles.link} ${isActive ? styles.active : ''}`}
            >
              <Icon size={20} aria-hidden="true" />
              {label}
            </NavLink>
          </li>
        ))}
      </ul>
    </nav>
  )
}
