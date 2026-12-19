import { zodResolver } from '@hookform/resolvers/zod'
import { CircleCheck, TriangleAlert } from 'lucide-react'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { Link } from 'react-router'
import { z } from 'zod'

import { ApiError, isConnectionError } from '../../shared/api'
import { LOGIN_PATH } from '../../shared/auth'
import { Button, Card, FormField, TextField } from '../../shared/design-system'
import { Notice, StandalonePage } from '../../shared/standalone'
import { requestPasswordReset } from './password-api'
import styles from './ForgotPasswordPage.module.css'

/** Always this text: the screen never says whether the email is registered. */
export const FORGOT_PASSWORD_MESSAGE =
  'Si el correo está registrado, te enviamos un enlace para restablecer tu contraseña.'
const CONNECTION_MESSAGE =
  'No pudimos conectar con el servidor. Revisa tu conexión e inténtalo de nuevo.'
const UNEXPECTED_MESSAGE = 'No pudimos enviar la solicitud. Inténtalo de nuevo en unos minutos.'

const forgotSchema = z.object({
  email: z
    .string()
    .trim()
    .min(1, 'Escribe tu correo electrónico')
    .pipe(z.email('Escribe un correo válido, por ejemplo nombre@hotel.mx')),
})
type ForgotFormValues = z.input<typeof forgotSchema>

/** The only failure worth telling is the rate limit (the API writes its message in Spanish). */
function failureMessageFrom(error: unknown): string {
  if (error instanceof ApiError && error.status === 429) return error.message
  return isConnectionError(error) ? CONNECTION_MESSAGE : UNEXPECTED_MESSAGE
}

/** `/recuperar`: asks for the email and sends the recovery link. */
export function Component() {
  const [sent, setSent] = useState(false)
  const [failure, setFailure] = useState<string | null>(null)
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<ForgotFormValues>({
    resolver: zodResolver(forgotSchema),
    defaultValues: { email: '' },
  })

  async function send(values: ForgotFormValues) {
    setFailure(null)
    try {
      await requestPasswordReset(values.email.trim())
      setSent(true)
    } catch (error) {
      setFailure(failureMessageFrom(error))
    }
  }

  return (
    <StandalonePage>
      <Card>
        <h1 className={styles.title}>Recupera tu contraseña</h1>
        {sent ? (
          <>
            <div className={styles.form}>
              <Notice icon={CircleCheck} tone="success" role="status">
                <p>{FORGOT_PASSWORD_MESSAGE}</p>
              </Notice>
            </div>
            <Link to={LOGIN_PATH} className={styles.back}>
              Volver a iniciar sesión
            </Link>
          </>
        ) : (
          <>
            <p className={styles.subtitle}>
              Escribe tu correo y te enviamos un enlace para elegir una contraseña nueva.
            </p>
            <form
              noValidate
              className={styles.form}
              onSubmit={(event) => {
                void handleSubmit(send)(event)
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
              <Button type="submit" requiresConnection={false} loading={isSubmitting} fullWidth>
                {isSubmitting ? 'Enviando…' : 'Enviar enlace'}
              </Button>
            </form>
            <Link to={LOGIN_PATH} className={styles.back}>
              Volver a iniciar sesión
            </Link>
          </>
        )}
      </Card>
    </StandalonePage>
  )
}
