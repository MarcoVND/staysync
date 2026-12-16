import type { ComponentProps } from 'react'

import { classNames } from '../../class-names'
import { useFieldControlProps } from '../FormField/field-context'
import controlStyles from '../FormField/control.module.css'
import styles from './Textarea.module.css'

/** Multi-line text. Pass `ref`/`{...register('name')}` straight through (React Hook Form). */
export function Textarea({ className, rows = 3, ...rest }: ComponentProps<'textarea'>) {
  const fieldProps = useFieldControlProps()
  return (
    <textarea
      rows={rows}
      className={classNames(controlStyles.control, styles.textarea, className)}
      {...fieldProps}
      {...rest}
    />
  )
}
