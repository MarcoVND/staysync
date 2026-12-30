import * as DropdownMenu from '@radix-ui/react-dropdown-menu'
import { ChevronDown, LogOut, UserRound } from 'lucide-react'
import { Link } from 'react-router'

import { ACCOUNT_PATH } from '../../route-access'

import styles from './UserMenu.module.css'

export interface UserMenuProps {
  fullName: string
  /** Role in Spanish, e.g. «Gerente». */
  roleLabel: string
  onLogout: () => void
  /** Page of «Mi cuenta». */
  accountPath?: string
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

/** Account menu: who is logged in, with which role, «Mi cuenta» and «Cerrar sesión». */
export function UserMenu({ fullName, roleLabel, onLogout, accountPath = ACCOUNT_PATH, size = 'md' }: UserMenuProps) {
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
        <DropdownMenu.Content className={styles.menu} data-size={size} align="end" sideOffset={6} collisionPadding={8}>
          <div className={styles.identity}>
            <p className={styles.name}>{fullName}</p>
            <p className={styles.role}>{roleLabel}</p>
          </div>
          <DropdownMenu.Separator className={styles.separator} />
          <DropdownMenu.Item asChild className={styles.item}>
            <Link to={accountPath}>
              <UserRound size={18} aria-hidden="true" />
              Mi cuenta
            </Link>
          </DropdownMenu.Item>
          <DropdownMenu.Item className={styles.item} onSelect={onLogout}>
            <LogOut size={18} aria-hidden="true" />
            Cerrar sesión
          </DropdownMenu.Item>
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  )
}
