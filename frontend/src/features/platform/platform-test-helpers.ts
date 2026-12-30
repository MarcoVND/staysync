import type { PanelRole, PanelUser } from '../../shared/auth'
import { PANEL_ROLE_MODULES } from '../../shared/auth'

export const API = '/plataforma'

export function panelUser(role: PanelRole = 'super_admin', mfaEnabled = true): PanelUser {
  return {
    id: 9,
    full_name: 'Rosa Prueba',
    email: 'rosa@staysync.dev',
    role,
    mfa_enabled: mfaEnabled,
    modules: [...PANEL_ROLE_MODULES[role]],
  }
}

export function sessionBody(user: PanelUser = panelUser()) {
  return {
    status: 'authenticated',
    access_token: 'panel-token',
    token_type: 'bearer',
    expires_in: 900,
    idle_timeout: 1800,
    user,
  }
}

export const SETUP_DATA = {
  secret: 'JBSWY3DPEHPK3PXPJBSWY3DP',
  otpauth_uri:
    'otpauth://totp/StaySync%20Admin:rosa%40staysync.dev?secret=JBSWY3DPEHPK3PXPJBSWY3DP&issuer=StaySync%20Admin',
}
