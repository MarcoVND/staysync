/**
 * The permission matrix of the StaySync panel, the other half of the API's `PLATFORM_ROLE_ACCESS`.
 * `panel-permissions.test.ts` checks it against the shared fixture. Never mixed with the hotels' one.
 */
export type PanelRole = 'super_admin' | 'support'

export const PANEL_ROLE_LABELS: Readonly<Record<PanelRole, string>> = {
  super_admin: 'Super admin',
  support: 'Soporte',
}

export type PanelModule =
  | 'hotel_list'
  | 'hotel_lifecycle'
  | 'manager_invitations'
  | 'support_access'
  | 'platform_team'
  | 'platform_audit'

export const PANEL_ROLE_MODULES: Readonly<Record<PanelRole, readonly PanelModule[]>> = {
  super_admin: [
    'hotel_list',
    'hotel_lifecycle',
    'manager_invitations',
    'support_access',
    'platform_team',
    'platform_audit',
  ],
  support: ['hotel_list', 'manager_invitations', 'support_access'],
}

export function panelCan(role: PanelRole, module: PanelModule): boolean {
  return PANEL_ROLE_MODULES[role].includes(module)
}
