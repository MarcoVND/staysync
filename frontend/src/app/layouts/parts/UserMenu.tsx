import * as DropdownMenu from '@radix-ui/react-dropdown-menu'
import { ChevronDown, LogOut } from 'lucide-react'

import styles from './UserMenu.module.css'

export interface UserMenuProps {
  fullName: string
  /** Role in Spanish, e.g. «Gerente». */
  roleLabel: string
  onLogout: () => void
  /** `lg` guarantees a 48 px trigger (housekeeping). */
  size?: 'md' | 'lg'
}

function initialsOf(fullName: string): string {
  return fullName
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((word) => word.charAt(0).toUpperCase())
    .join('')
}

/** Account menu: who is logged in, with which role, and «Cerrar sesión». */
export function UserMenu({ fullName, roleLabel, onLogout, size = 'md' }: UserMenuProps) {
  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger
        className={styles.trigger}
        data-size={size}
        aria-label={`Menú de usuario, ${fullName}`}
      >
        <span className={styles.avatar} aria-hidden="true">
          {initialsOf(fullName)}
        </span>
        <ChevronDown size={16} aria-hidden="true" className={styles.chevron} />
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content className={styles.menu} align="end" sideOffset={6} collisionPadding={8}>
          <div className={styles.identity}>
            <p className={styles.name}>{fullName}</p>
            <p className={styles.role}>{roleLabel}</p>
          </div>
          <DropdownMenu.Separator className={styles.separator} />
          <DropdownMenu.Item className={styles.item} onSelect={onLogout}>
            <LogOut size={18} aria-hidden="true" />
            Cerrar sesión
          </DropdownMenu.Item>
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  )
}
