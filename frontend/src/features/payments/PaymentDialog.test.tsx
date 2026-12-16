import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { hotelSessionStore } from '../../shared/auth'
import { apiFailure, mockApi, signInAs } from '../../shared/testing/api-test-helpers'
import { mockMatchMedia } from '../../test/match-media'
import { paymentsApi, registeredPayment, renderPaymentDialog } from './payments-test-helpers'

async function openDialog() {
  return await screen.findByRole('dialog', { name: 'Registrar cobro' })
}

function postedBodies(api: ReturnType<typeof mockApi>) {
  return api.mock.calls.filter(([, init]) => init?.method === 'POST').map(([, init]) => init?.body)
}

describe('PaymentDialog', () => {
  beforeEach(() => {
    mockMatchMedia(true)
    signInAs('receptionist')
  })
  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  it('preselects the concept and prefills the amount to cover', async () => {
    mockApi(paymentsApi({}))
    renderPaymentDialog({ initialConcept: 'deposit', suggestedAmount: '1200.00', balanceDue: '2400.00' })
    const dialog = await openDialog()

    expect(within(dialog).getByRole('combobox', { name: /Concepto/ })).toHaveValue('deposit')
    expect(within(dialog).getByRole('textbox', { name: /Monto/ })).toHaveValue('1200.00')
    expect(within(dialog).getByText('Saldo pendiente').nextElementSibling).toHaveTextContent('$2,400.00')
  })

  it('shows the change live while the cash received is typed', async () => {
    const user = userEvent.setup()
    mockApi(paymentsApi({}))
    renderPaymentDialog({ suggestedAmount: '350' })
    const dialog = await openDialog()

    await user.type(within(dialog).getByRole('textbox', { name: /Recibido/ }), '500')

    expect(within(dialog).getByText('$150.00', { selector: 'strong' })).toBeVisible()
    expect(within(dialog).getByText('Cambio total').nextElementSibling).toHaveTextContent('$150.00')
  })

  it('asks for the reference of a transfer and for the amounts before sending anything', async () => {
    const user = userEvent.setup()
    const api = mockApi(paymentsApi({}))
    renderPaymentDialog({})
    const dialog = await openDialog()

    await user.click(within(dialog).getByRole('button', { name: 'Registrar cobro' }))
    expect(await within(dialog).findByText('Escribe el monto')).toBeVisible()

    await user.selectOptions(within(dialog).getByRole('combobox', { name: 'Método' }), 'transfer')
    await user.type(within(dialog).getByRole('textbox', { name: /Monto/ }), '100')
    await user.click(within(dialog).getByRole('button', { name: 'Registrar cobro' }))

    expect(await within(dialog).findByText('Captura la referencia')).toBeVisible()
    expect(postedBodies(api)).toEqual([])
  })

  it('refuses cash received below the amount', async () => {
    const user = userEvent.setup()
    const api = mockApi(paymentsApi({}))
    renderPaymentDialog({ suggestedAmount: '100' })
    const dialog = await openDialog()

    await user.type(within(dialog).getByRole('textbox', { name: /Recibido/ }), '50')
    await user.click(within(dialog).getByRole('button', { name: 'Registrar cobro' }))

    expect(await within(dialog).findByText('Lo recibido no puede ser menor al monto')).toBeVisible()
    expect(postedBodies(api)).toEqual([])
  })

  it('does not let the total exceed the pending balance', async () => {
    const user = userEvent.setup()
    const api = mockApi(paymentsApi({}))
    renderPaymentDialog({ suggestedAmount: '600', balanceDue: '500' })
    const dialog = await openDialog()

    expect(
      within(dialog).getByText('El total no puede rebasar el saldo pendiente de $500.00'),
    ).toBeVisible()
    await user.click(within(dialog).getByRole('button', { name: 'Registrar cobro' }))

    expect(postedBodies(api)).toEqual([])
  })

  it('sends a payment split across methods and shows the confirmation', async () => {
    const user = userEvent.setup()
    const api = mockApi(
      paymentsApi({ onPay: () => registeredPayment({ reservation_confirmed: true }) }),
    )
    renderPaymentDialog({ suggestedAmount: '500', balanceDue: '2400', depositToConfirm: '1200' })
    const dialog = await openDialog()

    await user.type(within(dialog).getByRole('textbox', { name: /Recibido/ }), '600')
    await user.click(within(dialog).getByRole('button', { name: 'Agregar forma de pago' }))
    const second = within(dialog).getByRole('group', { name: 'Forma de pago 2' })
    await user.selectOptions(within(second).getByRole('combobox', { name: 'Método' }), 'transfer')
    await user.type(within(second).getByRole('textbox', { name: /Monto/ }), '700')
    await user.type(within(second).getByRole('textbox', { name: /Referencia/ }), 'SPEI-99')
    expect(within(dialog).getByText(/la reservación pasará a/)).toBeVisible()

    await user.click(within(dialog).getByRole('button', { name: 'Registrar cobro' }))

    expect(await screen.findByRole('dialog', { name: 'Cobro registrado' })).toBeVisible()
    expect(screen.getByText('Confirmada')).toBeVisible()
    expect(postedBodies(api)).toEqual([
      {
        concept: 'deposit',
        lines: [
          { method: 'cash', amount: '500', amount_received: '600' },
          { method: 'transfer', amount: '700', reference: 'SPEI-99' },
        ],
      },
    ])
    await user.click(screen.getByRole('button', { name: 'Ver comprobante' }))
    expect(await screen.findByRole('heading', { name: 'Pantalla del comprobante' })).toBeVisible()
  })

  it('shows the messages of the API next to the line they belong to', async () => {
    const user = userEvent.setup()
    mockApi(
      paymentsApi({
        onPay: () => {
          throw apiFailure(422, 'validation_error', 'Revisa los datos', {
            'lines.0.amount': ['Usa máximo 2 decimales'],
          })
        },
      }),
    )
    renderPaymentDialog({ suggestedAmount: '100' })
    const dialog = await openDialog()

    await user.click(within(dialog).getByRole('button', { name: 'Registrar cobro' }))

    expect(await within(dialog).findByText('Usa máximo 2 decimales')).toBeVisible()
  })
})

describe('PaymentDialog without an open shift', () => {
  beforeEach(() => {
    mockMatchMedia(true)
    signInAs('receptionist')
  })
  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  it('offers «Abrir turno» and keeps the payment blocked while the register is closed', async () => {
    const user = userEvent.setup()
    mockApi(paymentsApi({ shift: null }))
    renderPaymentDialog({ suggestedAmount: '100' })
    const dialog = await openDialog()

    expect(
      await within(dialog).findByText('Necesitas un turno de caja abierto para cobrar'),
    ).toBeVisible()
    expect(within(dialog).getByRole('button', { name: 'Registrar cobro' })).toBeDisabled()

    await user.click(within(dialog).getByRole('button', { name: 'Abrir turno' }))
    expect(await screen.findByRole('dialog', { name: 'Abrir turno' })).toBeVisible()
  })

  it('shows the same offer when the API answers 409 no_open_shift', async () => {
    const user = userEvent.setup()
    mockApi(
      paymentsApi({
        onPay: () => {
          throw apiFailure(409, 'no_open_shift', 'Abre un turno de caja para poder cobrar')
        },
      }),
    )
    renderPaymentDialog({ suggestedAmount: '100' })
    const dialog = await openDialog()
    expect(
      within(dialog).queryByText('Necesitas un turno de caja abierto para cobrar'),
    ).not.toBeInTheDocument()

    await user.click(within(dialog).getByRole('button', { name: 'Registrar cobro' }))

    await waitFor(() => {
      expect(
        within(dialog).getByText('Necesitas un turno de caja abierto para cobrar'),
      ).toBeVisible()
    })
    expect(within(dialog).getByRole('button', { name: 'Abrir turno' })).toBeVisible()
  })
})
