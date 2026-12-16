import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { hotelSessionStore } from '../../shared/auth'
import { apiFailure, mockApi, signInAs } from '../../shared/testing/api-test-helpers'
import { renderWithProviders } from '../../shared/testing/render-with-providers'
import { receiptRecord } from './payments-test-helpers'
import { Component as ReceiptPage } from './ReceiptPage'
import type { ReceiptRecord } from './payments-api'

function receiptApi(receipt: ReceiptRecord, onPost?: (path: string) => unknown) {
  return mockApi((path, init) => {
    if (path === '/comprobantes/31' && !init?.method) return receipt
    if (init?.method === 'POST') return onPost?.(path)
    throw new Error(`Unexpected request ${path}`)
  })
}

function renderReceipt() {
  return renderWithProviders(<ReceiptPage />, {
    path: '/comprobantes/31',
    routePath: '/comprobantes/:id',
  })
}

describe('ReceiptPage', () => {
  beforeEach(() => {
    signInAs('receptionist')
  })
  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  it('shows hotel, location, number, date, folio, guest, concept, lines, change, balance and cashier', async () => {
    receiptApi(receiptRecord())
    renderReceipt()

    const sheet = await screen.findByRole('article', { name: 'Comprobante C-000007' })
    const text = within(sheet)
    expect(text.getByText('Hotel Real del Gorrión')).toBeVisible()
    expect(text.getByText('Torre Norte')).toBeVisible()
    expect(text.getByText('C-000007')).toBeVisible()
    expect(text.getByText('1 mar 2026, 09:30')).toBeVisible()
    expect(text.getByText('R-000044')).toBeVisible()
    expect(text.getByText('José Muñoz')).toBeVisible()
    expect(text.getByText('Anticipo')).toBeVisible()
    expect(text.getByText(/Efectivo/)).toBeVisible()
    expect(text.getByText(/Recibido \$600\.00/)).toBeVisible()
    expect(text.getByText(/Transferencia/)).toBeVisible()
    expect(text.getByText(/Ref\. SPEI-99/)).toBeVisible()
    expect(text.getByText('Total pagado').nextElementSibling).toHaveTextContent('$1,200.00')
    expect(text.getByText('Cambio').nextElementSibling).toHaveTextContent('$100.00')
    expect(text.getByText('Saldo restante').nextElementSibling).toHaveTextContent('$1,200.00')
    expect(text.getByText('Cobró: Ana López')).toBeVisible()
  })

  it('switches between letter and 80 mm ticket', async () => {
    const user = userEvent.setup()
    receiptApi(receiptRecord())
    renderReceipt()
    const sheet = await screen.findByRole('article', { name: 'Comprobante C-000007' })
    const initialClass = sheet.className

    await user.selectOptions(screen.getByRole('combobox', { name: 'Tamaño de impresión' }), 'ticket')

    expect(screen.getByRole('article', { name: 'Comprobante C-000007' }).className).not.toBe(
      initialClass,
    )
  })

  it('prints and then saves printed_at', async () => {
    const user = userEvent.setup()
    const print = vi.spyOn(window, 'print').mockImplementation(() => undefined)
    const api = receiptApi(receiptRecord(), () => receiptRecord({ printed_at: '2026-03-01T15:31:00Z' }))
    renderReceipt()

    await user.click(await screen.findByRole('button', { name: 'Imprimir' }))

    expect(print).toHaveBeenCalledOnce()
    await waitFor(() => {
      expect(api).toHaveBeenCalledWith('/comprobantes/31/impreso', { method: 'POST' })
    })
    expect(await screen.findByText('Este comprobante ya se imprimió.')).toBeVisible()
  })

  it('sends the receipt by email', async () => {
    const user = userEvent.setup()
    const api = receiptApi(receiptRecord(), () => ({ recipient_email: 'jose@correo.mx' }))
    renderReceipt()

    await user.click(await screen.findByRole('button', { name: 'Enviar por correo' }))

    expect(await screen.findByText('Comprobante enviado')).toBeVisible()
    expect(api).toHaveBeenCalledWith('/comprobantes/31/enviar', { method: 'POST' })
  })

  it('disables «Enviar por correo» when the guest has no email', async () => {
    receiptApi(receiptRecord({ guest_email: null }))
    renderReceipt()

    expect(await screen.findByRole('button', { name: 'Enviar por correo' })).toBeDisabled()
    expect(screen.getByText(/no tiene correo registrado/)).toBeVisible()
    expect(screen.getByRole('button', { name: 'Imprimir' })).toBeEnabled()
  })

  it('says so when the email could not be queued', async () => {
    const user = userEvent.setup()
    receiptApi(receiptRecord(), () => {
      throw apiFailure(422, 'validation_error', 'Revisa los datos', {
        email: ['El huésped no tiene correo registrado; imprime el comprobante'],
      })
    })
    renderReceipt()

    await user.click(await screen.findByRole('button', { name: 'Enviar por correo' }))

    expect(await screen.findByText('No se pudo enviar el comprobante')).toBeVisible()
  })

  it('shows an error state when the receipt does not exist', async () => {
    mockApi(() => {
      throw apiFailure(404, 'not_found', 'No se encontró el recurso solicitado')
    })
    renderReceipt()

    expect(await screen.findByText('No se encontró el comprobante.')).toBeVisible()
  })
})
