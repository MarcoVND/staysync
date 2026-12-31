import { zodResolver } from '@hookform/resolvers/zod'
import { TriangleAlert } from 'lucide-react'
import { useState } from 'react'
import { Controller, useForm } from 'react-hook-form'

import { ApiError } from '../../shared/api'
import { Button, FormField } from '../../shared/design-system'
import { Notice } from '../../shared/standalone'
import { CodeInput } from './CodeInput'
import { codeSchema } from './code-schema'
import { platformErrorMessage } from './platform-errors'
import styles from './Platform.module.css'

export interface CodeFormProps {
  submitLabel: string
  /** Sends the code. A rejection stays in the form, next to the field if the code was wrong. */
  onSubmit: (code: string) => Promise<void>
  autoFocus?: boolean
}

export function CodeForm({ submitLabel, onSubmit, autoFocus }: CodeFormProps) {
  const [failure, setFailure] = useState<string | null>(null)
  const {
    control,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm({ resolver: zodResolver(codeSchema), defaultValues: { code: '' } })

  async function send({ code }: { code: string }) {
    setFailure(null)
    try {
      await onSubmit(code)
    } catch (error) {
      const fieldMessage = error instanceof ApiError ? error.fieldMessage('code') : undefined
      if (fieldMessage) setError('code', { message: fieldMessage }, { shouldFocus: true })
      else {
        setFailure(
          platformErrorMessage(error, 'No pudimos revisar el código. Inténtalo de nuevo en unos minutos.'),
        )
      }
    }
  }

  return (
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
      <FormField label="Código de 6 dígitos" error={errors.code?.message} required>
        <Controller
          control={control}
          name="code"
          render={({ field }) => <CodeInput {...field} autoFocus={autoFocus} />}
        />
      </FormField>
      <Button type="submit" requiresConnection={false} loading={isSubmitting} fullWidth>
        {isSubmitting ? 'Verificando…' : submitLabel}
      </Button>
    </form>
  )
}
