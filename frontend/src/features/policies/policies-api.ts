import { hotelClient } from '../../shared/auth'

export type ValidityUnit = 'day' | 'month'

export const VALIDITY_UNIT_LABELS: Readonly<Record<ValidityUnit, string>> = {
  day: 'Días',
  month: 'Meses',
}

/** `GET /api/politicas`. The percentage is a decimal string («50.00»); the times are `HH:MM`. */
export interface Policies {
  deposit_percentage: string
  hold_hours: number
  reschedule_validity_value: number
  reschedule_validity_unit: ValidityUnit
  check_in_time: string
  check_out_time: string
  /** IANA time zone of the hotel, e.g. `America/Mexico_City`. */
  timezone: string
  /** Who changed the policies last; `null` while they still have the values the hotel started with. */
  updated_by: { id: number; full_name: string } | null
  /** When they were last changed (an instant: show it in the hotel time zone). */
  updated_at: string
}

/** What `PUT /api/politicas` takes: every policy, because it replaces them all. */
export type PoliciesInput = Omit<Policies, 'updated_by' | 'updated_at'>

export const policiesQueryKeys = {
  all: ['policies'] as const,
}

export function fetchPolicies(): Promise<Policies> {
  return hotelClient.request<Policies>('/politicas')
}

export function savePolicies(input: PoliciesInput): Promise<Policies> {
  return hotelClient.request<Policies>('/politicas', { method: 'PUT', body: input })
}
