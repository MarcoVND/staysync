import * as DropdownMenu from '@radix-ui/react-dropdown-menu'
import { Ellipsis } from 'lucide-react'
import { NavLink, useLocation } from 'react-router'

import { VisuallyHidden, type ButtonSize } from '../../../shared/design-system'
import type { NavigationItem } from '../menu-config'
import { visibleCount } from './unread-count'
import styles from './BottomBar.module.css'

export interface BottomBarProps {
  items: readonly NavigationItem[]
  /** `lg` guarantees 48 px touch targets (housekeeping). */
  size?: ButtonSize
  /** What is unread in a tab, by the id of its item. Zero shows nothing. */
  unreadCounts?: Partial<Record<string, number>>
}

/**
 * Phone navigation. Items flagged `inBottomBar` are shown; if others remain they go under «Más».
 * With no flagged items the first four stay visible so the bar is never empty.
 */
export function BottomBar({ items, size = 'md', unreadCounts = {} }: BottomBarProps) {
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
              <span className={styles.icon}>
                <Icon size={22} aria-hidden="true" />
                <UnreadBadge count={unreadCounts[id] ?? 0} />
              </span>
              <span className={styles.label}>{compactLabel ?? label}</span>
              <UnreadText count={unreadCounts[id] ?? 0} />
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

function UnreadBadge({ count }: { count: number }) {
  if (count === 0) return null
  return (
    <span className={styles.badge} aria-hidden="true">
      {visibleCount(count)}
    </span>
  )
}

/** The count in the accessible name, after the label. */
function UnreadText({ count }: { count: number }) {
  if (count === 0) return null
  return <VisuallyHidden>, {count} sin leer</VisuallyHidden>
}
