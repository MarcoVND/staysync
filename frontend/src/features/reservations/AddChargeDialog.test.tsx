import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { hotelSessionStore } from '../../shared/auth'
import { apiFailure, mockApi, signInAs } from '../../shared/testing/api-test-helpers'
import { mockMatchMedia } from '../../test/match-media'
import type { ExtraCharge } from '../extra-charges/extra-charges-api'
import {
  detailApi,
  renderReservationDetail,
  reservationDetail,
} from './reservation-detail-test-helpers'
import type { ReservationCharge } from './reservation-charges-api'
import type { ReservationDetail } from './reservations-api'

const CATALOG: ExtraCharge[] = [
  { id: 1, name: 'Mascota', suggested_amount: '200.00', is_system: true, is_active: true },
  { id: 2, name: 'Salida tardía', suggested_amount: '350.50', is_system: true, is_active: true },
]

function chargeRecord(overrides: Partial<ReservationCharge> = {}): ReservationCharge {
  return {
    id: 5,
    extra_charge_type_id: 1,
    description: 'Mascota',
    reservation_room_id: 7,
    room_code: '101',
    quantity: 2,
    unit_amount: '200.00',
    subtotal: '400.00',
    created_by_id: 1,
    created_by_name: 'Ana López',
    created_at: '2026-03-10T18:00:00Z',
    ...overrides,
  }
}

function inHouseReservation(overrides: Partial<ReservationDetail> = {}) {
  return reservationDetail({
    status: 'in_house',
    hold_expires_at: null,
    allowed_actions: ['register_payment', 'add_charge', 'check_out', 'rollback_status'],
    rollback_target: 'confirmed',
    ...overrides,
  })
}

describe('extra charges of the stay (HU-19)', () => {
  beforeEach(() => {
    mockMatchMedia(true)
    signInAs('receptionist')
  })
  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  async function openDialog() {
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Agregar cargo' }))
    const dialog = await screen.findByRole('dialog', { name: 'Agregar cargo' })
    return { user, dialog }
  }

  it('shows the button only when the API allows adding a charge', async () => {
    mockApi(
      detailApi({
        reservation: () => inHouseReservation({ allowed_actions: ['register_payment'] }),
      }),
    )
    renderReservationDetail()

    await screen.findByRole('heading', { name: /Reservación/ })
    expect(screen.queryByRole('button', { name: 'Agregar cargo' })).not.toBeInTheDocument()
  })

  it('offers the button in a stay', async () => {
    mockApi(detailApi({ reservation: () => inHouseReservation(), catalog: CATALOG }))
    renderReservationDetail()

    expect(await screen.findByRole('button', { name: 'Agregar cargo' })).toBeVisible()
  })

  it('prefills the suggested amount, lets it be adjusted and shows the live subtotal', async () => {
    mockApi(detailApi({ reservation: () => inHouseReservation(), catalog: CATALOG }))
    renderReservationDetail()

    const { user, dialog } = await openDialog()
    await waitFor(() => {
      expect(within(dialog).getByRole('option', { name: 'Mascota' })).toBeInTheDocument()
    })
    await user.selectOptions(within(dialog).getByLabelText(/^Cargo/), 'Mascota')

    const amount = within(dialog).getByLabelText(/Monto unitario/)
    expect(amount).toHaveValue('200.00')
    expect(dialog).toHaveTextContent('$200.00')

    await user.clear(within(dialog).getByLabelText(/Cantidad/))
    await user.type(within(dialog).getByLabelText(/Cantidad/), '3')
    expect(dialog).toHaveTextContent('$600.00')

    await user.clear(amount)
    await user.type(amount, '150.50')
    expect(dialog).toHaveTextContent('$451.50')
  })

  it('«Otro» requires a description and a quantity above 0 before sending', async () => {
    const api = mockApi(detailApi({ reservation: () => inHouseReservation(), catalog: CATALOG }))
    renderReservationDetail()

    const { user, dialog } = await openDialog()
    await user.click(within(dialog).getByRole('button', { name: 'Agregar cargo' }))
    expect(await within(dialog).findByText('Elige un cargo del catálogo u «Otro»')).toBeVisible()

    await user.selectOptions(within(dialog).getByLabelText(/^Cargo/), 'Otro')
    expect(within(dialog).getByLabelText(/Monto unitario/)).toHaveValue('')
    await user.type(within(dialog).getByLabelText(/Monto unitario/), '40')
    await user.clear(within(dialog).getByLabelText(/Cantidad/))
    await user.type(within(dialog).getByLabelText(/Cantidad/), '0')
    await user.click(within(dialog).getByRole('button', { name: 'Agregar cargo' }))

    expect(await within(dialog).findByText('Captura la descripción del cargo')).toBeVisible()
    expect(within(dialog).getByText('La cantidad debe ser mayor que 0')).toBeVisible()
    expect(api.mock.calls.some(([, init]) => init?.method === 'POST')).toBe(false)
  })

  it('sends a free charge for a room, refreshes the account and the list without reloading', async () => {
    let charges: ReservationCharge[] = []
    let current = inHouseReservation()
    const api = mockApi(
      detailApi({
        reservation: () => current,
        charges: () => charges,
        catalog: CATALOG,
        onPost: () => {
          charges = [
            chargeRecord({
              id: 9,
              extra_charge_type_id: null,
              description: 'Lavandería',
              quantity: 3,
              unit_amount: '40.00',
              subtotal: '120.00',
            }),
          ]
          current = inHouseReservation({
            account: {
              ...current.account,
              charges_total: '120.00',
              total: '2520.00',
              balance_due: '2520.00',
            },
          })
          return charges[0]
        },
      }),
    )
    renderReservationDetail()

    const { user, dialog } = await openDialog()
    await user.selectOptions(within(dialog).getByLabelText(/Habitación/), '101 · Doble')
    await user.selectOptions(within(dialog).getByLabelText(/^Cargo/), 'Otro')
    await user.type(within(dialog).getByLabelText(/Descripción/), '  Lavandería ')
    await user.clear(within(dialog).getByLabelText(/Cantidad/))
    await user.type(within(dialog).getByLabelText(/Cantidad/), '3')
    await user.type(within(dialog).getByLabelText(/Monto unitario/), '40')
    await user.click(within(dialog).getByRole('button', { name: 'Agregar cargo' }))

    await waitFor(() => {
      expect(screen.queryByRole('dialog', { name: 'Agregar cargo' })).not.toBeInTheDocument()
    })
    const post = api.mock.calls.find(([, init]) => init?.method === 'POST')
    expect(post?.[0]).toBe('/reservaciones/44/cargos')
    expect(post?.[1]?.body).toEqual({
      description: 'Lavandería',
      reservation_room_id: 7,
      quantity: 3,
      unit_amount: '40',
    })
    // The account tab refreshed by itself: the new total and the charge in the list.
    await user.click(screen.getByRole('tab', { name: 'Estado de cuenta' }))
    expect(await screen.findByRole('cell', { name: 'Lavandería' })).toBeVisible()
    expect(screen.getByRole('cell', { name: '$120.00' })).toBeVisible()
    // The balance (header and account) and the total moved with the charge.
    expect(screen.getAllByText('$2,520.00', { selector: 'dd' }).length).toBeGreaterThanOrEqual(2)
  })

  it('sends a catalog charge by its id with the adjusted amount', async () => {
    const api = mockApi(
      detailApi({
        reservation: () => inHouseReservation(),
        catalog: CATALOG,
        onPost: () => chargeRecord(),
      }),
    )
    renderReservationDetail()

    const { user, dialog } = await openDialog()
    await waitFor(() => {
      expect(within(dialog).getByRole('option', { name: 'Salida tardía' })).toBeInTheDocument()
    })
    await user.selectOptions(within(dialog).getByLabelText(/^Cargo/), 'Salida tardía')
    await user.clear(within(dialog).getByLabelText(/Monto unitario/))
    await user.type(within(dialog).getByLabelText(/Monto unitario/), '300')
    await user.click(within(dialog).getByRole('button', { name: 'Agregar cargo' }))

    await waitFor(() => {
      expect(screen.queryByRole('dialog', { name: 'Agregar cargo' })).not.toBeInTheDocument()
    })
    const post = api.mock.calls.find(([, init]) => init?.method === 'POST')
    expect(post?.[1]?.body).toEqual({ extra_charge_type_id: 2, quantity: 1, unit_amount: '300' })
  })

  it('shows the message of the API when the status no longer allows it', async () => {
    mockApi(
      detailApi({
        reservation: () => inHouseReservation(),
        catalog: CATALOG,
        onPost: () => {
          throw apiFailure(
            409,
            'charge_not_allowed',
            'No se pueden agregar cargos a una reservación «Finalizada»: solo en estancia',
          )
        },
      }),
    )
    renderReservationDetail()

    const { user, dialog } = await openDialog()
    await user.selectOptions(within(dialog).getByLabelText(/^Cargo/), 'Otro')
    await user.type(within(dialog).getByLabelText(/Descripción/), 'Extra')
    await user.type(within(dialog).getByLabelText(/Monto unitario/), '10')
    await user.click(within(dialog).getByRole('button', { name: 'Agregar cargo' }))

    expect(await within(dialog).findByText(/solo en estancia/)).toBeVisible()
  })
})
