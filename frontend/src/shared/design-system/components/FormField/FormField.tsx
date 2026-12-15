import { useId, type ReactNode } from 'react'

import { FieldContext } from './field-context'
import styles from './FormField.module.css'

export interface FormFieldProps {
  label: string
  /** Hint under the control. */
  help?: string
  /** Error text (e.g. `errors.email?.message` from React Hook Form). Makes the control invalid. */
  error?: string
  required?: boolean
  /** The control: TextField, Select, DatePicker... */
  children: ReactNode
}

/** Label + control + help + error, wired with ids so screen readers read them with the control. */
export function FormField({ label, help, error, required = false, children }: FormFieldProps) {
  const baseId = useId()
  const controlId = `${baseId}-control`
  const helpId = help ? `${baseId}-help` : undefined
  const errorId = error ? `${baseId}-error` : undefined
  const describedBy = [helpId, errorId].filter(Boolean).join(' ') || undefined

  return (
    <FieldContext value={{ controlId, describedBy, invalid: Boolean(error), required }}>
      <div className={styles.field}>
        <label htmlFor={controlId} className={styles.label}>
          {label}
          {required && (
            <span className={styles.required} aria-hidden="true">
              {' '}
              *
            </span>
          )}
        </label>
        {children}
        {help && (
          <p id={helpId} className={styles.help}>
            {help}
          </p>
        )}
        {error && (
          <p id={errorId} role="alert" className={styles.error}>
            {error}
          </p>
        )}
      </div>
    </FieldContext>
  )
}
