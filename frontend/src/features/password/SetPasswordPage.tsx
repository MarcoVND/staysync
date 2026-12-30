import { LOGIN_PATH } from '../../shared/auth'
import { fetchAuthTokenSummary, resetPassword, type AuthTokenSummary } from './password-api'
import { SetPasswordScreen, type SetPasswordFlow } from './SetPasswordScreen'

export const REQUEST_ANOTHER_LINK_PATH = '/recuperar'

const HOTEL_FLOW: SetPasswordFlow<AuthTokenSummary> = {
  welcomeTo: (summary) => summary.hotel_name,
  fetchSummary: fetchAuthTokenSummary,
  savePassword: resetPassword,
  loginPath: LOGIN_PATH,
  anotherLink: {
    hint: 'Pide un enlace nuevo para continuar.',
    path: REQUEST_ANOTHER_LINK_PATH,
    label: 'Pedir otro enlace',
  },
}

/** `/restablecer?token=` and `/activar-cuenta?token=`: the links of the hotels app. */
export function Component() {
  return <SetPasswordScreen flow={HOTEL_FLOW} />
}
