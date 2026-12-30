import { zodResolver } from '@hookform/resolvers/zod'
import { ArrowLeft, CircleCheck, Clock, TriangleAlert } from 'lucide-react'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { useNavigate, useSearchParams } from 'react-router'

import { platformPathAfterLogin } from '../../app/platform-access'
import {
  activatePanelMfa,
  loginPanelUser,
  PANEL_HOME_PATH,
  panelSessionStore,
  RETURN_TO_PARAM,
  startPanelMfaSetup,
  verifyPanelCode,
  type MfaSetupData,
} from '../../shared/auth'
import { Button, Card, classNames, FormField, TextField } from '../../shared/design-system'
import { Notice, StandalonePage } from '../../shared/standalone'
import { loginFailureFrom } from '../login/login-error'
import { loginSchema, type LoginFormValues } from '../login/login-schema'
import { PasswordInput } from '../password/PasswordInput'
import { CodeForm } from './CodeForm'
import { MfaSetupSteps } from './MfaSetupSteps'
import { isExpiredLogin } from './platform-errors'
import { usePlatformTheme } from './use-platform-theme'
import styles from './Platform.module.css'

type LoginStep =
  | { name: 'password' }
  | { name: 'code'; mfaToken: string }
  | { name: 'setup'; setupToken: string; setup: MfaSetupData }

const STEP_EXPIRED_MESSAGE = 'Pasó demasiado tiempo. Escribe tu contraseña de nuevo.'

const REASON_NOTICES = {
  'sesion-expirada': {
    icon: Clock,
    title: 'Tu sesión expiró',
    hint: 'Inicia sesión de nuevo para continuar.',
    tone: 'warning',
    role: 'alert',
  },
  'cuenta-activada': {
    icon: CircleCheck,
    title: 'Tu cuenta está lista. Ya puedes iniciar sesión.',
    hint: null,
    tone: 'success',
    role: 'status',
  },
  'contrasena-actualizada': {
    icon: CircleCheck,
    title: 'Tu contraseña se actualizó. Ya puedes iniciar sesión.',
    hint: null,
    tone: 'success',
    role: 'status',
  },
} as const

function ReasonNotice({ reason }: { reason: string | null }) {
  if (reason === null || !Object.hasOwn(REASON_NOTICES, reason)) return null
  const notice = REASON_NOTICES[reason as keyof typeof REASON_NOTICES]
  return (
    <Notice icon={notice.icon} tone={notice.tone} role={notice.role} title={notice.title}>
      {notice.hint && <p>{notice.hint}</p>}
    </Notice>
  )
}

function PasswordStep({
  initialFailure,
  onAccepted,
}: {
  initialFailure: string | null
  /** The password was right: what comes next, or null if the session is already open. */
  onAccepted: (next: LoginStep | null) => Promise<void>
}) {
  const [failure, setFailure] = useState(initialFailure)
  const [passwordVisible, setPasswordVisible] = useState(false)
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginFormValues>({
    resolver: zodResolver(loginSchema),
    defaultValues: { email: '', password: '' },
  })

  async function signIn(values: LoginFormValues) {
    setFailure(null)
    try {
      const result = await loginPanelUser({ email: values.email.trim(), password: values.password })
      if (result.status === 'mfa_required') {
        await onAccepted({ name: 'code', mfaToken: result.mfaToken })
      } else if (result.status === 'mfa_setup_required') {
        const setup = await startPanelMfaSetup(result.setupToken)
        await onAccepted({ name: 'setup', setupToken: result.setupToken, setup })
      } else {
        await onAccepted(null)
      }
    } catch (error) {
      setFailure(loginFailureFrom(error).message)
    }
  }

  return (
    <Card>
      <h1 className={styles.title}>Iniciar sesión en el panel</h1>
      <p className={styles.subtitle}>Solo para el equipo de StaySync.</p>
      <form
        noValidate
        className={classNames(styles.form, styles.formSpaced)}
        onSubmit={(event) => {
          void handleSubmit(signIn)(event)
        }}
      >
        {failure && (
          <Notice icon={TriangleAlert} tone="danger">
            <p>{failure}</p>
          </Notice>
        )}
        <FormField label="Correo electrónico" error={errors.email?.message} required>
          <TextField
            type="email"
            autoComplete="username"
            inputMode="email"
            autoCapitalize="none"
            spellCheck={false}
            {...register('email')}
          />
        </FormField>
        <FormField label="Contraseña" error={errors.password?.message} required>
          <PasswordInput
            visible={passwordVisible}
            onToggleVisibility={() => {
              setPasswordVisible((visible) => !visible)
            }}
            autoComplete="current-password"
            {...register('password')}
          />
        </FormField>
        <Button type="submit" requiresConnection={false} loading={isSubmitting} fullWidth>
          {isSubmitting ? 'Entrando…' : 'Iniciar sesión'}
        </Button>
      </form>
    </Card>
  )
}

/** `/admin/login`: password, then the 6-digit code or, for a super admin without it, its setup. */
export function Component() {
  usePlatformTheme()
  const [searchParams] = useSearchParams()
  const navigate = useNavigate()
  const [step, setStep] = useState<LoginStep>({ name: 'password' })
  const [expiredMessage, setExpiredMessage] = useState<string | null>(null)

  async function enterPanel() {
    const user = panelSessionStore.getSession()?.user
    if (user === undefined) return
    const requested = searchParams.get(RETURN_TO_PARAM)
    await navigate(platformPathAfterLogin(user.role, requested, PANEL_HOME_PATH), { replace: true })
  }

  function backToPassword(message: string | null) {
    setExpiredMessage(message)
    setStep({ name: 'password' })
  }

  /** The temporary token of the step ran out: only the password can start again. */
  async function finishLogin(send: () => Promise<void>) {
    try {
      await send()
    } catch (error) {
      if (!isExpiredLogin(error)) throw error
      backToPassword(STEP_EXPIRED_MESSAGE)
      return
    }
    await enterPanel()
  }

  const backButton = (
    <Button
      variant="ghost"
      icon={ArrowLeft}
      requiresConnection={false}
      className={styles.back}
      onClick={() => {
        backToPassword(null)
      }}
    >
      Usar otra cuenta
    </Button>
  )

  return (
    <StandalonePage brand="StaySync Admin">
      {step.name === 'password' && (
        <>
          {expiredMessage === null && <ReasonNotice reason={searchParams.get('motivo')} />}
          <PasswordStep
            initialFailure={expiredMessage}
            onAccepted={async (next) => {
              if (next === null) await enterPanel()
              else setStep(next)
            }}
          />
        </>
      )}
      {step.name === 'code' && (
        <Card>
          <h1 className={styles.title}>Verifica que eres tú</h1>
          <p className={styles.subtitle}>Escribe el código que muestra tu app autenticadora.</p>
          <div className={styles.formSpaced}>
            <CodeForm
              autoFocus
              submitLabel="Entrar"
              onSubmit={(code) => finishLogin(() => verifyPanelCode(step.mfaToken, code))}
            />
          </div>
          {backButton}
        </Card>
      )}
      {step.name === 'setup' && (
        <Card>
          <h1 className={styles.title}>Activa tu segundo factor</h1>
          <p className={styles.subtitle}>
            Es obligatorio para un super admin. Desde ahora te pediremos un código al entrar.
          </p>
          <div className={styles.formSpaced}>
            <MfaSetupSteps
              setup={step.setup}
              onActivate={(code) => finishLogin(() => activatePanelMfa(code, step.setupToken))}
            />
          </div>
          {backButton}
        </Card>
      )}
    </StandalonePage>
  )
}
