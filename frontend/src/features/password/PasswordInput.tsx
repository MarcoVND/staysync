import { Eye, EyeOff } from 'lucide-react'
import type { ComponentProps } from 'react'

import { classNames, IconButton, TextField } from '../../shared/design-system'
import styles from './PasswordInput.module.css'

export interface PasswordInputProps extends Omit<ComponentProps<typeof TextField>, 'type'> {
  visible: boolean
  onToggleVisibility: () => void
  /** Accessible names of the button; the defaults suit a form that toggles all its fields. */
  showLabel?: string
  hideLabel?: string
}

/**
 * Password field with its show/hide button inside. Visibility is controlled by the caller so a
 * form can show or hide several fields with one button, or give each its own. Place it inside a `FormField`.
 */
export function PasswordInput({
  visible,
  onToggleVisibility,
  showLabel = 'Mostrar contraseñas',
  hideLabel = 'Ocultar contraseñas',
  className,
  ...inputProps
}: PasswordInputProps) {
  return (
    <div className={styles.row}>
      <TextField
        type={visible ? 'text' : 'password'}
        className={classNames(styles.input, className)}
        {...inputProps}
      />
      <IconButton
        icon={visible ? EyeOff : Eye}
        label={visible ? hideLabel : showLabel}
        aria-pressed={visible}
        className={styles.toggle}
        onClick={onToggleVisibility}
      />
    </div>
  )
}
