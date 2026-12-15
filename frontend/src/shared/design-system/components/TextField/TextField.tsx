import type { ComponentProps } from 'react'

import { classNames } from '../../class-names'
import { useFieldControlProps } from '../FormField/field-context'
import controlStyles from '../FormField/control.module.css'

/** Text input. Pass `ref`/`{...register('name')}` straight through (React Hook Form). */
export function TextField({ className, type = 'text', ...rest }: ComponentProps<'input'>) {
  const fieldProps = useFieldControlProps()
  return (
    <input
      type={type}
      className={classNames(controlStyles.control, className)}
      {...fieldProps}
      {...rest}
    />
  )
}
