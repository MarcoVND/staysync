import { format } from 'date-fns'
import { DayPicker } from 'react-day-picker'
import { es } from 'react-day-picker/locale'
import 'react-day-picker/style.css'
import { useState, type ComponentProps } from 'react'

import '../CalendarPopover/calendar.css'
import { CalendarPopover } from '../CalendarPopover/CalendarPopover'

export interface DatePickerProps {
  /** The chosen calendar day (local), or undefined. */
  value: Date | undefined
  onChange: (value: Date | undefined) => void
  placeholder?: string
  /** Days that cannot be picked, e.g. `{ before: new Date() }`. */
  disabledDays?: ComponentProps<typeof DayPicker>['disabled']
  disabled?: boolean
  'aria-label'?: string
}

/** Single date picker in Spanish (Mexico). Closes when a day is chosen. */
export function DatePicker({
  value,
  onChange,
  placeholder = 'Selecciona una fecha',
  disabledDays,
  disabled,
  ...rest
}: DatePickerProps) {
  const [open, setOpen] = useState(false)

  return (
    <CalendarPopover
      displayValue={value ? format(value, 'd MMM yyyy', { locale: es }).replace('.', '') : undefined}
      placeholder={placeholder}
      open={open}
      onOpenChange={setOpen}
      disabled={disabled}
      {...rest}
    >
      <DayPicker
        className="staysync-calendar"
        mode="single"
        locale={es}
        selected={value}
        defaultMonth={value}
        disabled={disabledDays}
        onSelect={(day) => {
          onChange(day)
          setOpen(false)
        }}
      />
    </CalendarPopover>
  )
}
