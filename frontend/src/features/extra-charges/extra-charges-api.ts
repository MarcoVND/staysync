import { hotelClient } from '../../shared/auth'

/** A row of `GET /api/cargos-extra?include_inactive=true`. The amount is a decimal string («150.00»). */
export interface ExtraCharge {
  id: number
  name: string
  suggested_amount: string
  /** The system finds these charges by itself (such as the late check-out): they cannot be deactivated. */
  is_system: boolean
  is_active: boolean
}

/** The editable fields, as `POST` and `PATCH /api/cargos-extra` take them. */
export interface ExtraChargeInput {
  name: string
  /** A decimal string with up to two decimals: money is never a float. */
  suggested_amount: string
}

export const extraChargesQueryKeys = {
  all: ['extra-charges'] as const,
  catalog: ['extra-charges', 'catalog'] as const,
  /** What the staff can apply to a stay: only the active charges. */
  active: ['extra-charges', 'active'] as const,
}

/** The manager's screen needs the closed charges too, to reactivate them. */
export function fetchExtraCharges(): Promise<ExtraCharge[]> {
  return hotelClient.request<ExtraCharge[]>('/cargos-extra?include_inactive=true')
}

/** The active charges of the catalog: the receptionist applies them to a stay (HU-19). */
export function fetchActiveExtraCharges(): Promise<ExtraCharge[]> {
  return hotelClient.request<ExtraCharge[]>('/cargos-extra')
}

export function createExtraCharge(input: ExtraChargeInput): Promise<ExtraCharge> {
  return hotelClient.request<ExtraCharge>('/cargos-extra', { method: 'POST', body: input })
}

export function updateExtraCharge(
  extraChargeId: number,
  changes: Partial<ExtraChargeInput> & { is_active?: boolean },
): Promise<ExtraCharge> {
  return hotelClient.request<ExtraCharge>(`/cargos-extra/${extraChargeId}`, {
    method: 'PATCH',
    body: changes,
  })
}
