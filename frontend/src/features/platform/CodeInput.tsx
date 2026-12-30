import type { Ref } from 'react'

import { TextField } from '../../shared/design-system'
import { normalizeCode } from './code-schema'
import styles from './Platform.module.css'

export interface CodeInputProps {
  value: string
  onChange: (code: string) => void
  onBlur?: () => void
  name?: string
  ref?: Ref<HTMLInputElement>
  autoFocus?: boolean
}

/** The 6 digits of the authenticator app. No `maxLength`: it would cut a pasted «123 456». */
export function CodeInput({ onChange, ...rest }: CodeInputProps) {
  return (
    <TextField
      {...rest}
      inputMode="numeric"
      autoComplete="one-time-code"
      className={styles.code}
      onChange={(event) => {
        onChange(normalizeCode(event.target.value))
      }}
    />
  )
}
