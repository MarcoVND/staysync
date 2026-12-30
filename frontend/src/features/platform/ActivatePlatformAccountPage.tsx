import { apiRequest } from '../../shared/api'
import { PANEL_LOGIN_PATH } from '../../shared/auth'
import type { LinkSummary } from '../password/password-api'
import { SetPasswordScreen, type SetPasswordFlow } from '../password/SetPasswordScreen'
import { usePlatformTheme } from './use-platform-theme'

const API = '/plataforma/auth/password'

const PLATFORM_FLOW: SetPasswordFlow<LinkSummary> = {
  brand: 'StaySync Admin',
  welcomeTo: () => 'StaySync Admin',
  fetchSummary: (token, signal) =>
    apiRequest<LinkSummary>(`${API}/token/${encodeURIComponent(token)}`, { signal }),
  savePassword: (token, password) =>
    apiRequest<undefined>(`${API}/reset`, { method: 'POST', body: { token, password } }),
  loginPath: PANEL_LOGIN_PATH,
  // The page that asks for a recovery link arrives with HU-35.
  anotherLink: {
    hint: 'Pide a un super admin que te envíe un enlace nuevo.',
    path: PANEL_LOGIN_PATH,
    label: 'Ir a iniciar sesión',
  },
}

/** `/admin/activar-cuenta?token=`: a member of the StaySync team defines their password. */
export function Component() {
  usePlatformTheme()
  return <SetPasswordScreen flow={PLATFORM_FLOW} />
}
