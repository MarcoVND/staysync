import { Building2, ScrollText, UserRound, UsersRound } from 'lucide-react'

import { panelCan, type PanelModule, type PanelRole } from '../shared/auth'
import type { NavigationItem } from './layouts/menu-config'

/** Module each page of the panel needs; `null` = any member. The router and the menu both read it. */
export const PLATFORM_PATH_MODULES = {
  '/admin/hoteles': 'hotel_list',
  '/admin/hoteles/nuevo': 'hotel_lifecycle',
  '/admin/hoteles/:id': 'hotel_list',
  '/admin/equipo': 'platform_team',
  '/admin/bitacora': 'platform_audit',
  '/admin/cuenta/seguridad': null,
} as const satisfies Record<string, PanelModule | null>

export type PlatformPath = keyof typeof PLATFORM_PATH_MODULES

export const PLATFORM_ACCOUNT_PATH: PlatformPath = '/admin/cuenta/seguridad'

export interface PlatformAccess {
  module: PanelModule | null
}

export function platformAccessFor(path: PlatformPath): { platformAccess: PlatformAccess } {
  return { platformAccess: { module: PLATFORM_PATH_MODULES[path] } }
}

export function platformRoleCanOpen(role: PanelRole, { module }: PlatformAccess): boolean {
  return module === null || panelCan(role, module)
}

const PLATFORM_MENU: readonly (NavigationItem & { path: PlatformPath })[] = [
  { id: 'hotels', label: 'Hoteles', path: '/admin/hoteles', icon: Building2 },
  { id: 'team', label: 'Equipo', path: '/admin/equipo', icon: UsersRound },
  { id: 'audit', label: 'Bitácora', path: '/admin/bitacora', icon: ScrollText },
  { id: 'account', label: 'Mi cuenta', path: PLATFORM_ACCOUNT_PATH, icon: UserRound },
]

export function platformMenuFor(role: PanelRole): NavigationItem[] {
  return PLATFORM_MENU.filter(({ path }) => platformRoleCanOpen(role, platformAccessFor(path).platformAccess))
}

/** After signing in: the page that was asked for, if it exists and the role can open it. */
export function platformPathAfterLogin(role: PanelRole, requestedPath: string | null, home: string): string {
  if (requestedPath !== null && Object.hasOwn(PLATFORM_PATH_MODULES, requestedPath)) {
    const { platformAccess } = platformAccessFor(requestedPath as PlatformPath)
    if (platformRoleCanOpen(role, platformAccess)) return requestedPath
  }
  return home
}
