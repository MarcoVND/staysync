import { format } from 'date-fns'
import { useState, type ComponentProps } from 'react'
import { DayPicker, type DateRange } from 'react-day-picker'
import { es } from 'react-day-picker/locale'
import 'react-day-picker/style.css'

import '../CalendarPopover/calendar.css'
import { CalendarPopover } from '../CalendarPopover/CalendarPopover'
import { useIsDesktop } from '../../use-media-query'

export type { DateRange }

export interface DateRangePickerProps {
  value: DateRange | undefined
  onChange: (value: DateRange | undefined) => void
  placeholder?: string
  /** Days that cannot be picked, e.g. `{ before: new Date() }`. */
  disabledDays?: ComponentProps<typeof DayPicker>['disabled']
  disabled?: boolean
  'aria-label'?: string
}

function formatDay(day: Date): string {
  return format(day, 'd MMM yyyy', { locale: es }).replace(/\./g, '')
}

function describeRange(range: DateRange | undefined): string | undefined {
  if (!range?.from) return undefined
  if (!range.to) return `${formatDay(range.from)} – …`
  return `${formatDay(range.from)} – ${formatDay(range.to)}`
}

/** Check-in / check-out range in Spanish (Mexico). Two months on desktop, one on mobile. */
export function DateRangePicker({
  value,
  onChange,
  placeholder = 'Selecciona las fechas',
  disabledDays,
  disabled,
  ...rest
}: DateRangePickerProps) {
  const [open, setOpen] = useState(false)
  const isDesktop = useIsDesktop()

  return (
    <CalendarPopover
      displayValue={describeRange(value)}
      placeholder={placeholder}
      open={open}
      onOpenChange={setOpen}
      disabled={disabled}
      {...rest}
    >
      <DayPicker
        className="staysync-calendar"
        mode="range"
        locale={es}
        numberOfMonths={isDesktop ? 2 : 1}
        selected={value}
        defaultMonth={value?.from}
        disabled={disabledDays}
        onSelect={(range) => {
          onChange(range)
          if (range?.from && range.to && range.from.getTime() !== range.to.getTime()) setOpen(false)
        }}
      />
    </CalendarPopover>
  )
}
