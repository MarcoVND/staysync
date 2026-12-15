import type { ComponentProps } from 'react'
import { Link } from 'react-router'

import { classNames } from '../../class-names'
import buttonStyles from '../Button/Button.module.css'
import type { ButtonSize, ButtonVariant } from '../Button/Button'

export interface ButtonLinkProps extends ComponentProps<typeof Link> {
  variant?: ButtonVariant
  size?: ButtonSize
}

/** A link (real navigation, keyboard and screen reader friendly) that looks like a `Button`. */
export function ButtonLink({
  variant = 'primary',
  size = 'md',
  className,
  ...rest
}: ButtonLinkProps) {
  return (
    <Link
      className={classNames(buttonStyles.button, buttonStyles[variant], buttonStyles[size], className)}
      {...rest}
    />
  )
}
