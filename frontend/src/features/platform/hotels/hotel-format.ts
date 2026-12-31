import type { SelectOption } from '../../../shared/design-system'
import { HOTEL_STATUS_APPEARANCE, HOTEL_STATUSES } from '../../../shared/design-system'

/** The panel belongs to no hotel: dates are shown in the time zone of the team member's device. */
export const PANEL_TIME_ZONE = Intl.DateTimeFormat().resolvedOptions().timeZone

export const NO_CONTACT = 'Sin contacto'

export const HOTEL_STATUS_FILTER_OPTIONS: readonly SelectOption[] = [
  { value: '', label: 'Todos los estados' },
  ...HOTEL_STATUSES.map((status) => ({
    value: status,
    label: HOTEL_STATUS_APPEARANCE[status].label,
  })),
]

/** Contact of a hotel in one line: email and phone, whichever exist. */
export function contactText(hotel: { contact_email: string | null; contact_phone: string | null }): string {
  const parts = [hotel.contact_email, hotel.contact_phone].filter((part): part is string => Boolean(part))
  return parts.length > 0 ? parts.join(' · ') : NO_CONTACT
}
