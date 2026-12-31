import { zodResolver } from '@hookform/resolvers/zod'
import { LinkIcon, TriangleAlert } from 'lucide-react'
import { useState } from 'react'
import { useForm, useWatch } from 'react-hook-form'
import { useNavigate, useSearchParams } from 'react-router'

import { ApiError, isConnectionError } from '../../shared/api'
import {
  Button,
  ButtonLink,
  Card,
  FormField,
  Spinner,
  TextField,
} from '../../shared/design-system'
import { Notice, StandalonePage } from '../../shared/standalone'
import type { AuthTokenPurpose, LinkSummary } from './password-api'
import { PasswordInput } from './PasswordInput'
import { PasswordStrengthIndicator } from './PasswordStrengthIndicator'
import { MIN_PASSWORD_LENGTH } from './password-strength'
import { setPasswordSchema, type SetPasswordFormValues } from './set-password-schema'
import { useAuthTokenSummary } from './use-auth-token-summary'
import styles from './SetPasswordPage.module.css'

const CONNECTION_MESSAGE =
  'No pudimos conectar con el servidor. Revisa tu conexión e inténtalo de nuevo.'
const UNEXPECTED_MESSAGE = 'No pudimos guardar tu contraseña. Inténtalo de nuevo en unos minutos.'

/** Which success message the login shows when the password is saved. */
const SUCCESS_REASON: Record<AuthTokenPurpose, string> = {
  password_reset: 'contrasena-actualizada',
  account_setup: 'cuenta-activada',
}

/** What changes between the hotels app and the StaySync panel. Define it outside the component. */
export interface SetPasswordFlow<TSummary extends LinkSummary> {
  brand?: string
  /** What the person opens, in the welcome title: the name of the hotel or of the panel. */
  welcomeTo: (summary: TSummary) => string
  fetchSummary: (token: string, signal?: AbortSignal) => Promise<TSummary>
  savePassword: (token: string, password: string) => Promise<unknown>
  loginPath: string
  /** What to do with a link that no longer works. */
  anotherLink: { hint: string; path: string; label: string }
}

interface SetPasswordFormProps {
  token: string
  purpose: AuthTokenPurpose
  flow: Pick<SetPasswordFlow<never>, 'savePassword' | 'loginPath'>
  /** The link stopped working while the form was open (used or expired in the meantime). */
  onLinkLost: (message: string) => void
}

function SetPasswordForm({ token, purpose, flow, onLinkLost }: SetPasswordFormProps) {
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
      await flow.savePassword(token, values.password)
      await navigate(`${flow.loginPath}?motivo=${SUCCESS_REASON[purpose]}`, { replace: true })
    } catch (error) {
      if (error instanceof ApiError && (error.status === 404 || error.status === 410)) {
        onLinkLost(error.message)
      } else if (error instanceof ApiError && error.status === 422) {
        const message = error.fieldMessage('password')
        if (message) setError('password', { message })
        else setFailure(UNEXPECTED_MESSAGE)
      } else {
        setFailure(isConnectionError(error) ? CONNECTION_MESSAGE : UNEXPECTED_MESSAGE)
      }
    }
  }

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
        <PasswordInput
          visible={passwordVisible}
          onToggleVisibility={() => {
            setPasswordVisible((visible) => !visible)
          }}
          autoComplete="new-password"
          {...register('password')}
        />
      </FormField>
      <PasswordStrengthIndicator password={password} />
      <FormField label="Confirma tu contraseña" error={errors.confirmation?.message} required>
        <TextField type={fieldType} autoComplete="new-password" {...register('confirmation')} />
      </FormField>
      <Button type="submit" requiresConnection={false} loading={isSubmitting} fullWidth>
        {isSubmitting ? 'Guardando…' : 'Guardar contraseña'}
      </Button>
    </form>
  )
}

function UnusableLink({
  message,
  anotherLink,
}: {
  message: string
  anotherLink: SetPasswordFlow<never>['anotherLink']
}) {
  return (
    <Card>
      <h1 className={styles.title}>No pudimos abrir el enlace</h1>
      <div className={styles.form}>
        <Notice icon={LinkIcon} title={message}>
          <p>{anotherLink.hint}</p>
        </Notice>
        <ButtonLink to={anotherLink.path} replace>
          {anotherLink.label}
        </ButtonLink>
      </div>
    </Card>
  )
}

/**
 * One screen for the recovery and the activation links. What it says (recovery or welcome) depends
 * on the `purpose` the API reports for the token, not on the URL.
 */
export function SetPasswordScreen<TSummary extends LinkSummary>({
  flow,
}: {
  flow: SetPasswordFlow<TSummary>
}) {
  const [searchParams] = useSearchParams()
  const token = searchParams.get('token')
  const { state, retry } = useAuthTokenSummary(token, flow.fetchSummary)
  const [lostMessage, setLostMessage] = useState<string | null>(null)

  let content
  if (lostMessage !== null) {
    content = <UnusableLink message={lostMessage} anotherLink={flow.anotherLink} />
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
    content = <UnusableLink message={state.message} anotherLink={flow.anotherLink} />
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
        <h1 className={styles.title}>
          {state.summary.purpose === 'account_setup'
            ? `Bienvenido a ${flow.welcomeTo(state.summary)}, define tu contraseña`
            : 'Restablece tu contraseña'}
        </h1>
        <p className={styles.subtitle}>Cuenta: {state.summary.email}</p>
        {token && (
          <SetPasswordForm
            token={token}
            purpose={state.summary.purpose}
            flow={flow}
            onLinkLost={setLostMessage}
          />
        )}
      </Card>
    )
  }

  return <StandalonePage brand={flow.brand}>{content}</StandalonePage>
}
