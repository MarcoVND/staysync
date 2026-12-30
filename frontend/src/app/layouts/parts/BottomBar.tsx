import * as DropdownMenu from '@radix-ui/react-dropdown-menu'
import { Ellipsis } from 'lucide-react'
import { NavLink, useLocation } from 'react-router'

import type { ButtonSize } from '../../../shared/design-system'
import type { NavigationItem } from '../menu-config'
import styles from './BottomBar.module.css'

export interface BottomBarProps {
  items: readonly NavigationItem[]
  /** `lg` guarantees 48 px touch targets (housekeeping). */
  size?: ButtonSize
}

/**
 * Phone navigation. Items flagged `inBottomBar` are shown; if others remain they go under «Más».
 * With no flagged items the first four stay visible so the bar is never empty.
 */
export function BottomBar({ items, size = 'md' }: BottomBarProps) {
  const { pathname } = useLocation()
  const flagged = items.filter((item) => item.inBottomBar)
  const visibleItems = flagged.length > 0 ? flagged : items.slice(0, 4)
  const overflowItems = items.filter((item) => !visibleItems.includes(item))
  const overflowIsActive = overflowItems.some((item) => item.path === pathname)

  return (
    <nav aria-label="Navegación principal" className={styles.bar} data-size={size}>
      <ul className={styles.list}>
        {visibleItems.map(({ id, label, compactLabel, path, icon: Icon }) => (
          <li key={id} className={styles.cell}>
            <NavLink
              to={path}
              end={path === '/'}
              className={({ isActive }) => `${styles.item} ${isActive ? styles.active : ''}`}
            >
              <Icon size={22} aria-hidden="true" />
              <span className={styles.label}>{compactLabel ?? label}</span>
            </NavLink>
          </li>
        ))}
        {overflowItems.length > 0 && (
          <li className={styles.cell}>
            <DropdownMenu.Root>
              <DropdownMenu.Trigger
                className={`${styles.item} ${overflowIsActive ? styles.active : ''}`}
              >
                <Ellipsis size={22} aria-hidden="true" />
                <span className={styles.label}>Más</span>
              </DropdownMenu.Trigger>
              <DropdownMenu.Portal>
                <DropdownMenu.Content
                  className={styles.menu}
                  side="top"
                  align="end"
                  sideOffset={8}
                  collisionPadding={8}
                >
                  {overflowItems.map(({ id, label, path, icon: Icon }) => (
                    <DropdownMenu.Item key={id} asChild>
                      <NavLink to={path} className={styles.menuItem}>
                        <Icon size={20} aria-hidden="true" />
                        {label}
                      </NavLink>
                    </DropdownMenu.Item>
                  ))}
                </DropdownMenu.Content>
              </DropdownMenu.Portal>
            </DropdownMenu.Root>
          </li>
        )}
      </ul>
    </nav>
  )
}
