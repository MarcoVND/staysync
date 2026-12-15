import { Check } from 'lucide-react'
import type { ComponentProps, ReactNode } from 'react'

import { classNames } from '../../class-names'
import { useFieldControlProps } from '../FormField/field-context'
import styles from './Checkbox.module.css'

export interface CheckboxProps extends Omit<ComponentProps<'input'>, 'type' | 'children'> {
  label: ReactNode
}

/** Native checkbox, so it works with `register` and the keyboard for free; the whole row is the target. */
export function Checkbox({ label, className, ...rest }: CheckboxProps) {
  const fieldProps = useFieldControlProps()
  return (
    <label className={classNames(styles.row, className)}>
      <span className={styles.box}>
        <input type="checkbox" className={styles.input} {...fieldProps} {...rest} />
        <span className={styles.mark} aria-hidden="true">
          <Check size={14} strokeWidth={3} />
        </span>
      </span>
      <span>{label}</span>
    </label>
  )
}
