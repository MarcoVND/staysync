import * as Popover from '@radix-ui/react-popover'
import { Calendar } from 'lucide-react'
import type { ReactNode } from 'react'

import { classNames } from '../../class-names'
import controlStyles from '../FormField/control.module.css'
import { useFieldControlProps } from '../FormField/field-context'
import styles from './CalendarPopover.module.css'

export interface CalendarPopoverProps {
  /** Text of the selected value, or undefined when nothing is selected. */
  displayValue: string | undefined
  placeholder: string
  open: boolean
  onOpenChange: (open: boolean) => void
  disabled?: boolean
  /** Accessible name when the picker is not inside a FormField. */
  'aria-label'?: string
  /** The calendar. */
  children: ReactNode
}

/** Shared shell of DatePicker and DateRangePicker: a trigger that looks like a field and a popover. */
export function CalendarPopover({
  displayValue,
  placeholder,
  open,
  onOpenChange,
  disabled,
  children,
  ...rest
}: CalendarPopoverProps) {
  const fieldProps = useFieldControlProps()
  return (
    <Popover.Root open={open} onOpenChange={onOpenChange}>
      <Popover.Trigger asChild>
        <button
          type="button"
          disabled={disabled}
          className={classNames(controlStyles.control, styles.trigger)}
          {...fieldProps}
          {...rest}
        >
          <span className={displayValue ? undefined : styles.placeholder}>
            {displayValue ?? placeholder}
          </span>
          <Calendar size={18} aria-hidden="true" />
        </button>
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content
          className={styles.content}
          align="start"
          sideOffset={6}
          collisionPadding={8}
        >
          {children}
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  )
}
