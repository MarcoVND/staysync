import type { ComponentProps, ReactNode } from 'react'

import { classNames } from '../../class-names'
import { useFieldControlProps } from '../FormField/field-context'
import styles from './Switch.module.css'

export interface SwitchProps extends Omit<ComponentProps<'input'>, 'type' | 'role' | 'children'> {
  label: ReactNode
}

/** An on/off setting that takes effect right away. Native checkbox with the `switch` role. */
export function Switch({ label, className, ...rest }: SwitchProps) {
  const fieldProps = useFieldControlProps()
  return (
    <label className={classNames(styles.row, className)}>
      <span className={styles.track}>
        <input type="checkbox" role="switch" className={styles.input} {...fieldProps} {...rest} />
        <span className={styles.thumb} aria-hidden="true" />
      </span>
      <span>{label}</span>
    </label>
  )
}
