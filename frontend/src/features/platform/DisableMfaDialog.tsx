import { zodResolver } from '@hookform/resolvers/zod'
import { TriangleAlert } from 'lucide-react'
import { useId, useState } from 'react'
import { Controller, useForm } from 'react-hook-form'
import { z } from 'zod'

import { ApiError } from '../../shared/api'
import { disablePanelMfa } from '../../shared/auth'
import { Button, FormField, Modal } from '../../shared/design-system'
import { Notice } from '../../shared/standalone'
import { PasswordInput } from '../password/PasswordInput'
import { CodeInput } from './CodeInput'
import { codeRule } from './code-schema'
import { platformErrorMessage } from './platform-errors'
import styles from './Platform.module.css'

const disableSchema = z.object({
  password: z.string().min(1, 'Escribe tu contraseña'),
  code: codeRule,
})

export interface DisableMfaDialogProps {
  onClose: () => void
  onDisabled: () => void
}

/** Mount it only while it is open, so the password never survives a cancel. */
export function DisableMfaDialog({ onClose, onDisabled }: DisableMfaDialogProps) {
  const formId = useId()
  const [failure, setFailure] = useState<string | null>(null)
  const [passwordVisible, setPasswordVisible] = useState(false)
  const {
    register,
    control,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm({ resolver: zodResolver(disableSchema), defaultValues: { password: '', code: '' } })

  async function disable({ password, code }: z.output<typeof disableSchema>) {
    setFailure(null)
    try {
      await disablePanelMfa(password, code)
      onDisabled()
    } catch (error) {
      if (error instanceof ApiError) {
        for (const field of ['password', 'code'] as const) {
          const message = error.fieldMessage(field)
          if (message) {
            setError(field, { message }, { shouldFocus: true })
            return
          }
        }
      }
      setFailure(
        platformErrorMessage(error, 'No pudimos desactivarlo. Inténtalo de nuevo en unos minutos.'),
      )
    }
  }

  return (
    <Modal
      open
      onOpenChange={(open) => {
        if (!open) onClose()
      }}
      title="Desactivar segundo factor"
      description="Tu cuenta quedará protegida solo por tu contraseña."
      footer={
        <div className={styles.actions}>
          <Button variant="ghost" onClick={onClose}>
            Cancelar
          </Button>
          <Button variant="danger" type="submit" form={formId} loading={isSubmitting}>
            Desactivar
          </Button>
        </div>
      }
    >
      <form
        id={formId}
        noValidate
        className={styles.form}
        onSubmit={(event) => {
          void handleSubmit(disable)(event)
        }}
      >
        {failure && (
          <Notice icon={TriangleAlert} tone="danger">
            <p>{failure}</p>
          </Notice>
        )}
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
        <FormField label="Código de 6 dígitos" error={errors.code?.message} required>
          <Controller
            control={control}
            name="code"
            render={({ field }) => <CodeInput {...field} />}
          />
        </FormField>
      </form>
    </Modal>
  )
}
