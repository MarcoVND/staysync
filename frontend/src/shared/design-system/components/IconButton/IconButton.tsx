import type { LucideIcon } from 'lucide-react'
import type { ComponentProps } from 'react'

import { classNames } from '../../class-names'
import type { ButtonSize } from '../Button/Button'
import styles from './IconButton.module.css'

export interface IconButtonProps extends Omit<ComponentProps<'button'>, 'children'> {
  icon: LucideIcon
  /** Accessible name: an icon alone says nothing to a screen reader. */
  label: string
  size?: ButtonSize
}

export function IconButton({
  icon: Icon,
  label,
  size = 'md',
  type = 'button',
  className,
  ...rest
}: IconButtonProps) {
  return (
    <button
      type={type}
      aria-label={label}
      className={classNames(styles.iconButton, styles[size], className)}
      {...rest}
    >
      <Icon size={20} aria-hidden="true" />
    </button>
  )
}
