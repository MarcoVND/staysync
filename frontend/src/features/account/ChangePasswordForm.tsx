import { zodResolver } from '@hookform/resolvers/zod'
import { TriangleAlert } from 'lucide-react'
import { useState } from 'react'
import { useForm, useWatch } from 'react-hook-form'

import { ApiError, isConnectionError } from '../../shared/api'
import { Button, Card, CardHeader, FormField, useToast } from '../../shared/design-system'
import { Notice } from '../../shared/standalone'
import { PasswordInput } from '../password/PasswordInput'
import { PasswordStrengthIndicator } from '../password/PasswordStrengthIndicator'
import { MIN_PASSWORD_LENGTH } from '../password/password-strength'
import { changePassword } from './account-api'
import { changePasswordSchema, type ChangePasswordFormValues } from './change-password-schema'
import styles from './AccountPage.module.css'

export const PASSWORD_CHANGED_MESSAGE = 'Tu contraseña se actualizó. Cerramos tus otras sesiones.'
const CONNECTION_MESSAGE =
  'No pudimos conectar con el servidor. Revisa tu conexión e inténtalo de nuevo.'
const UNEXPECTED_MESSAGE = 'No pudimos cambiar tu contraseña. Inténtalo de nuevo en unos minutos.'
const TOO_MANY_ATTEMPTS_CODE = 'too_many_attempts'
const SERVER_FIELDS = [
  ['current_password', 'currentPassword'],
  ['new_password', 'newPassword'],
] as const

const EMPTY_VALUES: ChangePasswordFormValues = {
  currentPassword: '',
  newPassword: '',
  confirmation: '',
}

function useVisibility() {
  const [visible, setVisible] = useState(false)
  return { visible, toggle: () => { setVisible((current) => !current) } }
}

/** «Cambiar contraseña»: current password, the new one with the live indicator, and its confirmation. */
export function ChangePasswordForm() {
  const { notify } = useToast()
  const [failure, setFailure] = useState<string | null>(null)
  const currentVisibility = useVisibility()
  const newVisibility = useVisibility()
  const confirmationVisibility = useVisibility()
  const {
    register,
    handleSubmit,
    control,
    reset,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<ChangePasswordFormValues>({
    resolver: zodResolver(changePasswordSchema),
    defaultValues: EMPTY_VALUES,
  })
  const newPassword = useWatch({ control, name: 'newPassword' })

  async function save(values: ChangePasswordFormValues) {
    setFailure(null)
    try {
      await changePassword(values.currentPassword, values.newPassword)
    } catch (error) {
      if (error instanceof ApiError && error.status === 422) {
        const fieldErrors = SERVER_FIELDS.filter(([apiField]) => error.fieldMessage(apiField))
        for (const [apiField, formField] of fieldErrors) {
          setError(formField, { type: 'server', message: error.fieldMessage(apiField) })
        }
        if (fieldErrors.length === 0) setFailure(UNEXPECTED_MESSAGE)
      } else if (error instanceof ApiError && error.code === TOO_MANY_ATTEMPTS_CODE) {
        setFailure(error.message)
      } else {
        setFailure(isConnectionError(error) ? CONNECTION_MESSAGE : UNEXPECTED_MESSAGE)
      }
      return
    }
    reset(EMPTY_VALUES)
    notify({ title: PASSWORD_CHANGED_MESSAGE, tone: 'success' })
  }

  return (
    <Card>
      <CardHeader
        title="Cambiar contraseña"
        description="Al cambiarla, cerramos tus sesiones en otros dispositivos y te avisamos por correo."
      />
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
        <FormField label="Contraseña actual" error={errors.currentPassword?.message} required>
          <PasswordInput
            visible={currentVisibility.visible}
            onToggleVisibility={currentVisibility.toggle}
            showLabel="Mostrar contraseña actual"
            hideLabel="Ocultar contraseña actual"
            autoComplete="current-password"
            {...register('currentPassword')}
          />
        </FormField>
        <FormField
          label="Nueva contraseña"
          help={`Mínimo ${MIN_PASSWORD_LENGTH} caracteres.`}
          error={errors.newPassword?.message}
          required
        >
          <PasswordInput
            visible={newVisibility.visible}
            onToggleVisibility={newVisibility.toggle}
            showLabel="Mostrar nueva contraseña"
            hideLabel="Ocultar nueva contraseña"
            autoComplete="new-password"
            {...register('newPassword')}
          />
        </FormField>
        <PasswordStrengthIndicator password={newPassword} />
        <FormField
          label="Confirma tu nueva contraseña"
          error={errors.confirmation?.message}
          required
        >
          <PasswordInput
            visible={confirmationVisibility.visible}
            onToggleVisibility={confirmationVisibility.toggle}
            showLabel="Mostrar confirmación"
            hideLabel="Ocultar confirmación"
            autoComplete="new-password"
            {...register('confirmation')}
          />
        </FormField>
        <div className={styles.actions}>
          <Button type="submit" loading={isSubmitting}>
            {isSubmitting ? 'Guardando…' : 'Cambiar contraseña'}
          </Button>
        </div>
      </form>
    </Card>
  )
}
