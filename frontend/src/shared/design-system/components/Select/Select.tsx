import { ChevronDown } from 'lucide-react'
import type { ComponentProps } from 'react'

import { classNames } from '../../class-names'
import { useFieldControlProps } from '../FormField/field-context'
import controlStyles from '../FormField/control.module.css'
import styles from './Select.module.css'

export interface SelectOption {
  value: string
  label: string
  disabled?: boolean
}

export interface SelectProps extends Omit<ComponentProps<'select'>, 'children'> {
  options: readonly SelectOption[]
  /** Disabled first option, e.g. «Selecciona una opción». */
  placeholder?: string
}

/**
 * Native select with the system's own picker: best keyboard, screen reader and phone support,
 * and it works with React Hook Form's `register` as is.
 */
export function Select({ options, placeholder, className, defaultValue, ...rest }: SelectProps) {
  const fieldProps = useFieldControlProps()
  const hasValueProp = rest.value !== undefined
  return (
    <span className={styles.wrapper}>
      <select
        className={classNames(controlStyles.control, styles.select, className)}
        defaultValue={hasValueProp ? undefined : (defaultValue ?? (placeholder ? '' : undefined))}
        {...fieldProps}
        {...rest}
      >
        {placeholder && (
          <option value="" disabled>
            {placeholder}
          </option>
        )}
        {options.map((option) => (
          <option key={option.value} value={option.value} disabled={option.disabled}>
            {option.label}
          </option>
        ))}
      </select>
      <ChevronDown className={styles.chevron} size={18} aria-hidden="true" />
    </span>
  )
}
