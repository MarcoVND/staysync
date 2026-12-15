import { zodResolver } from '@hookform/resolvers/zod'
import { Eye, EyeOff, LinkIcon, TriangleAlert } from 'lucide-react'
import { useState } from 'react'
import { useForm, useWatch } from 'react-hook-form'
import { useNavigate, useSearchParams } from 'react-router'

import { ApiError, isConnectionError } from '../../shared/api'
import { LOGIN_PATH } from '../../shared/auth'
import {
  Button,
  ButtonLink,
  Card,
  FormField,
  IconButton,
  Spinner,
  TextField,
} from '../../shared/design-system'
import { Notice, StandalonePage } from '../../shared/standalone'
import { resetPassword, type AuthTokenPurpose, type AuthTokenSummary } from './password-api'
import { PasswordStrengthIndicator } from './PasswordStrengthIndicator'
import { MIN_PASSWORD_LENGTH } from './password-strength'
import { setPasswordSchema, type SetPasswordFormValues } from './set-password-schema'
import { useAuthTokenSummary } from './use-auth-token-summary'
import styles from './SetPasswordPage.module.css'

export const REQUEST_ANOTHER_LINK_PATH = '/recuperar'
const CONNECTION_MESSAGE =
  'No pudimos conectar con el servidor. Revisa tu conexión e inténtalo de nuevo.'
const UNEXPECTED_MESSAGE = 'No pudimos guardar tu contraseña. Inténtalo de nuevo en unos minutos.'

/** Which success message the login shows when the password is saved. */
const SUCCESS_REASON: Record<AuthTokenPurpose, string> = {
  password_reset: 'contrasena-actualizada',
  account_setup: 'cuenta-activada',
}

function titleFor(summary: AuthTokenSummary): string {
  return summary.purpose === 'account_setup'
    ? `Bienvenido a ${summary.hotel_name}, define tu contraseña`
    : 'Restablece tu contraseña'
}

function firstMessage(error: ApiError, field: string): string | undefined {
  const messages = error.details?.[field]
  return Array.isArray(messages) && typeof messages[0] === 'string' ? messages[0] : undefined
}

interface SetPasswordFormProps {
  token: string
  summary: AuthTokenSummary
  /** The link stopped working while the form was open (used or expired in the meantime). */
  onLinkLost: (message: string) => void
}

function SetPasswordForm({ token, summary, onLinkLost }: SetPasswordFormProps) {
  const navigate = useNavigate()
  const [passwordVisible, setPasswordVisible] = useState(false)
  const [failure, setFailure] = useState<string | null>(null)
  const {
    register,
    handleSubmit,
    control,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<SetPasswordFormValues>({
    resolver: zodResolver(setPasswordSchema),
    defaultValues: { password: '', confirmation: '' },
  })
  const password = useWatch({ control, name: 'password' })

  async function save(values: SetPasswordFormValues) {
    setFailure(null)
    try {
      await resetPassword(token, values.password)
      await navigate(`${LOGIN_PATH}?motivo=${SUCCESS_REASON[summary.purpose]}`, { replace: true })
    } catch (error) {
      if (error instanceof ApiError && (error.status === 404 || error.status === 410)) {
        onLinkLost(error.message)
      } else if (error instanceof ApiError && error.status === 422) {
        const message = firstMessage(error, 'password')
        if (message) setError('password', { message })
        else setFailure(UNEXPECTED_MESSAGE)
      } else {
        setFailure(isConnectionError(error) ? CONNECTION_MESSAGE : UNEXPECTED_MESSAGE)
      }
    }
  }

  const PasswordIcon = passwordVisible ? EyeOff : Eye
  const fieldType = passwordVisible ? 'text' : 'password'

  return (
    <form
      noValidate
      className={styles.form}
      onSubmit={(event) => {
        void handleSubmit(save)(event)
      }}
    >
      {failure && (
        <Notice icon={TriangleAlert} tone="danger">
          <p>{failure}</p>
        </Notice>
      )}
      <FormField
        label="Nueva contraseña"
        help={`Mínimo ${MIN_PASSWORD_LENGTH} caracteres.`}
        error={errors.password?.message}
        required
      >
        <div className={styles.passwordRow}>
          <TextField
            type={fieldType}
            autoComplete="new-password"
            className={styles.passwordInput}
            {...register('password')}
          />
          <IconButton
            icon={PasswordIcon}
            label={passwordVisible ? 'Ocultar contraseñas' : 'Mostrar contraseñas'}
            aria-pressed={passwordVisible}
            className={styles.toggle}
            onClick={() => {
              setPasswordVisible((visible) => !visible)
            }}
          />
        </div>
      </FormField>
      <PasswordStrengthIndicator password={password} />
      <FormField label="Confirma tu contraseña" error={errors.confirmation?.message} required>
        <TextField type={fieldType} autoComplete="new-password" {...register('confirmation')} />
      </FormField>
      <Button type="submit" loading={isSubmitting} fullWidth>
        {isSubmitting ? 'Guardando…' : 'Guardar contraseña'}
      </Button>
    </form>
  )
}

function UnusableLink({ message }: { message: string }) {
  return (
    <Card>
      <h1 className={styles.title}>No pudimos abrir el enlace</h1>
      <div className={styles.form}>
        <Notice icon={LinkIcon} title={message}>
          <p>Pide un enlace nuevo para continuar.</p>
        </Notice>
        <ButtonLink to={REQUEST_ANOTHER_LINK_PATH} replace>
          Pedir otro enlace
        </ButtonLink>
      </div>
    </Card>
  )
}

/**
 * `/restablecer?token=` and `/activar-cuenta?token=`: one page for both links. What it says
 * (recovery or welcome) depends on the `purpose` the API reports for the token, not on the URL.
 */
export function Component() {
  const [searchParams] = useSearchParams()
  const token = searchParams.get('token')
  const { state, retry } = useAuthTokenSummary(token)
  const [lostMessage, setLostMessage] = useState<string | null>(null)

  let content
  if (lostMessage !== null) {
    content = <UnusableLink message={lostMessage} />
  } else if (state.status === 'loading') {
    content = (
      <Card>
        <div role="status" aria-busy="true" className={styles.loading}>
          <Spinner />
          <p>Validando tu enlace…</p>
        </div>
      </Card>
    )
  } else if (state.status === 'unusable') {
    content = <UnusableLink message={state.message} />
  } else if (state.status === 'failed') {
    content = (
      <Card>
        <h1 className={styles.title}>No pudimos abrir el enlace</h1>
        <div className={styles.form}>
          <Notice icon={TriangleAlert} tone="danger">
            <p>{state.message}</p>
          </Notice>
          <Button onClick={retry} fullWidth>
            Reintentar
          </Button>
        </div>
      </Card>
    )
  } else {
    content = (
      <Card>
        <h1 className={styles.title}>{titleFor(state.summary)}</h1>
        <p className={styles.subtitle}>Cuenta: {state.summary.email}</p>
        {token && <SetPasswordForm token={token} summary={state.summary} onLinkLost={setLostMessage} />}
      </Card>
    )
  }

  return <StandalonePage>{content}</StandalonePage>
}
