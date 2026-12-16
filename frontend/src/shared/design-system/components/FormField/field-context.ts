import { createContext, useContext } from 'react'

export interface FieldContextValue {
  controlId: string
  describedBy: string | undefined
  invalid: boolean
  required: boolean
}

export const FieldContext = createContext<FieldContextValue | null>(null)

export interface FieldControlProps {
  id?: string
  'aria-describedby'?: string
  'aria-invalid'?: true
  'aria-required'?: true
}

/**
 * What a control (input, select, date picker...) must spread to be wired to its FormField:
 * the id the label points to, the help/error text and the invalid state.
 * Outside a FormField it returns nothing, so the control still works on its own.
 */
export function useFieldControlProps(): FieldControlProps {
  const field = useContext(FieldContext)
  if (field === null) return {}
  return {
    id: field.controlId,
    'aria-describedby': field.describedBy,
    'aria-invalid': field.invalid ? true : undefined,
    'aria-required': field.required ? true : undefined,
  }
}
