import type { LucideIcon } from 'lucide-react'
import type { ComponentProps } from 'react'

import { OFFLINE_MESSAGE, useCanMutate } from '../../../connectivity'
import { classNames } from '../../class-names'
import type { ButtonSize } from '../Button/Button'
import styles from './IconButton.module.css'

export interface IconButtonProps extends Omit<ComponentProps<'button'>, 'children'> {
  icon: LucideIcon
  /** Accessible name: an icon alone says nothing to a screen reader. */
  label: string
  size?: ButtonSize
  /** The button saves something: it is disabled while there is no internet (see `Button`). */
  requiresConnection?: boolean
}

export function IconButton({
  icon: Icon,
  label,
  size = 'md',
  type = 'button',
  requiresConnection = false,
  disabled,
  title,
  className,
  ...rest
}: IconButtonProps) {
  const canMutate = useCanMutate()
  const offline = requiresConnection && !canMutate
  return (
    <button
      type={type}
      aria-label={label}
      disabled={disabled || offline}
      title={offline ? OFFLINE_MESSAGE : title}
      className={classNames(styles.iconButton, styles[size], className)}
      {...rest}
    >
      <Icon size={20} aria-hidden="true" />
    </button>
  )
}
