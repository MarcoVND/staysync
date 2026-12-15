import { zodResolver } from '@hookform/resolvers/zod'
import { Clock, Eye, EyeOff, Hotel, TriangleAlert } from 'lucide-react'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { Link, useNavigate, useSearchParams } from 'react-router'

import { RETURN_TO_PARAM, loginHotelUser } from '../../shared/auth'
import { Button, Card, FormField, IconButton, TextField } from '../../shared/design-system'
import { loginFailureFrom, type LoginFailure } from './login-error'
import { loginSchema, type LoginFormValues } from './login-schema'
import { postLoginPath } from './post-login-path'
import styles from './LoginPage.module.css'

const REASON_NOTICES = {
  'sesion-expirada': {
    icon: Clock,
    message: 'Tu sesión expiró',
    hint: 'Inicia sesión de nuevo para continuar.',
    suspended: false,
  },
  'hotel-suspendido': {
    icon: Hotel,
    message: 'Hotel suspendido, contacta a StaySync',
    hint: 'Mientras el hotel esté suspendido nadie puede iniciar sesión.',
    suspended: true,
  },
} as const

function noticeFor(reason: string | null) {
  return reason !== null && Object.hasOwn(REASON_NOTICES, reason)
    ? REASON_NOTICES[reason as keyof typeof REASON_NOTICES]
    : undefined
}

export const RECOVER_PASSWORD_PATH = '/recuperar-contrasena'

/** `/login`: email and password only; the API finds the hotel from the user. */
export function Component() {
  const [searchParams] = useSearchParams()
  const navigate = useNavigate()
  const notice = noticeFor(searchParams.get('motivo'))
  const [failure, setFailure] = useState<LoginFailure | null>(null)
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
      const user = await loginHotelUser({ email: values.email.trim(), password: values.password })
      await navigate(postLoginPath(user.role, searchParams.get(RETURN_TO_PARAM)), { replace: true })
    } catch (error) {
      setFailure(loginFailureFrom(error))
    }
  }

  const PasswordIcon = passwordVisible ? EyeOff : Eye

  return (
    <main className={styles.page}>
      <div className={styles.column}>
        <p className={styles.brand}>StaySync</p>
        {notice && (
          <div
            role="alert"
            className={`${styles.notice} ${notice.suspended ? styles.danger : ''}`}
          >
            <notice.icon size={20} aria-hidden="true" />
            <div>
              <p className={styles.noticeTitle}>{notice.message}</p>
              <p>{notice.hint}</p>
            </div>
          </div>
        )}
        <Card>
          <h1 className={styles.title}>Iniciar sesión</h1>
          <p className={styles.subtitle}>Entra con tu correo y tu contraseña.</p>
          <form
            noValidate
            className={styles.form}
            onSubmit={(event) => {
              void handleSubmit(signIn)(event)
            }}
          >
            {failure && (
              <div role="alert" className={`${styles.notice} ${styles.danger}`}>
                <TriangleAlert size={20} aria-hidden="true" />
                <p>{failure.message}</p>
              </div>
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
              <div className={styles.passwordRow}>
                <TextField
                  type={passwordVisible ? 'text' : 'password'}
                  autoComplete="current-password"
                  className={styles.passwordInput}
                  {...register('password')}
                />
                <IconButton
                  icon={PasswordIcon}
                  label={passwordVisible ? 'Ocultar contraseña' : 'Mostrar contraseña'}
                  aria-pressed={passwordVisible}
                  className={styles.toggle}
                  onClick={() => {
                    setPasswordVisible((visible) => !visible)
                  }}
                />
              </div>
            </FormField>
            <Link to={RECOVER_PASSWORD_PATH} className={styles.forgot}>
              ¿Olvidaste tu contraseña?
            </Link>
            <Button type="submit" loading={isSubmitting} fullWidth>
              {isSubmitting ? 'Entrando…' : 'Iniciar sesión'}
            </Button>
          </form>
        </Card>
      </div>
    </main>
  )
}
