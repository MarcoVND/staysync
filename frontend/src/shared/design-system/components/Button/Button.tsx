import type { LucideIcon } from 'lucide-react'
import type { ComponentProps } from 'react'

import { OFFLINE_MESSAGE, useCanMutate } from '../../../connectivity'
import { classNames } from '../../class-names'
import { Spinner } from '../Spinner/Spinner'
import styles from './Button.module.css'

export type ButtonVariant = 'primary' | 'secondary' | 'ghost' | 'danger'
/** `lg` is the 48px touch target of the housekeeping layout; `md` is 44px. */
export type ButtonSize = 'md' | 'lg'

export interface ButtonProps extends ComponentProps<'button'> {
  variant?: ButtonVariant
  size?: ButtonSize
  /** Shows a spinner, blocks clicks and sets `aria-busy`. */
  loading?: boolean
  /** Icon before the text. */
  icon?: LucideIcon
  fullWidth?: boolean
  /**
   * The button saves something, so it is disabled while there is no internet. Every `type="submit"`
   * does by default; set it on a save button that is not a submit, or `false` where the screen
   * handles a connection error itself (login, password recovery).
   */
  requiresConnection?: boolean
}

export function Button({
  variant = 'primary',
  size = 'md',
  loading = false,
  icon: Icon,
  fullWidth = false,
  type = 'button',
  requiresConnection = type === 'submit',
  disabled,
  title,
  className,
  children,
  ...rest
}: ButtonProps) {
  const canMutate = useCanMutate()
  const offline = requiresConnection && !canMutate
  return (
    <button
      type={type}
      className={classNames(
        styles.button,
        styles[variant],
        styles[size],
        fullWidth && styles.fullWidth,
        className,
      )}
      disabled={disabled || loading || offline}
      title={offline ? OFFLINE_MESSAGE : title}
      aria-busy={loading || undefined}
      {...rest}
    >
      {loading ? <Spinner /> : Icon && <Icon size={18} aria-hidden="true" />}
      {children}
    </button>
  )
}
