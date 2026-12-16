import { screen, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { hotelSessionStore } from '../../shared/auth'
import { apiFailure, mockApi, signInAs } from '../../shared/testing/api-test-helpers'
import { renderWithProviders } from '../../shared/testing/render-with-providers'
import type { SentEmail } from './reservations-api'
import { SentEmailsTab } from './SentEmailsTab'

function sentEmail(overrides: Partial<SentEmail> = {}): SentEmail {
  return {
    id: 1,
    type: 'reservation_confirmed',
    recipient_email: 'jose@correo.mx',
    status: 'sent',
    created_at: '2026-03-01T15:00:00Z',
    sent_at: '2026-03-01T15:01:00Z',
    ...overrides,
  }
}

function renderTab() {
  return renderWithProviders(<SentEmailsTab reservationId={44} />, { path: '/' })
}

describe('SentEmailsTab', () => {
  beforeEach(() => {
    signInAs('receptionist')
  })
  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  it('asks for the emails of the reservation and lists type, recipient, status and date', async () => {
    const api = mockApi(() => [
      sentEmail({ id: 2, type: 'payment_receipt', status: 'queued', sent_at: null, created_at: '2026-03-01T18:30:00Z' }),
      sentEmail(),
    ])

    renderTab()

    const table = await screen.findByRole('table', { name: 'Correos enviados al huésped' })
    expect(api.mock.calls[0]?.[0]).toBe('/reservaciones/44/correos')
    const [receipt, confirmation] = within(table).getAllByRole('row').slice(1) as [HTMLElement, HTMLElement]
    expect(within(receipt).getByText('Comprobante de pago')).toBeVisible()
    expect(within(receipt).getByText('En cola')).toBeVisible()
    expect(within(receipt).getByText('jose@correo.mx')).toBeVisible()
    expect(within(confirmation).getByText('Confirmación de reservación')).toBeVisible()
    expect(within(confirmation).getByText('Enviado')).toBeVisible()
  })

  it('shows the date in the time zone of the hotel', async () => {
    mockApi(() => [sentEmail({ sent_at: '2026-03-01T15:01:00Z' })])

    renderTab()

    // 15:01 UTC is 09:01 in Mexico City (UTC-6).
    expect(await screen.findByText(/9:01/)).toBeVisible()
  })

  it('shows the creation date while the email has not been sent and flags a failure', async () => {
    mockApi(() => [sentEmail({ status: 'failed', sent_at: null, created_at: '2026-03-02T03:30:00Z' })])

    renderTab()

    expect(await screen.findByText('Falló')).toBeVisible()
    expect(screen.getByText(/1 mar 2026/)).toBeVisible()
  })

  it.each([
    ['reservation_changed', 'Cambios en la reservación'],
    ['reservation_rescheduled', 'Reprogramación de fechas'],
    ['reservation_cancelled', 'Cancelación'],
    ['arrival_reminder', 'Recordatorio de llegada'],
  ] as const)('names the type %s in Spanish', async (type, label) => {
    mockApi(() => [sentEmail({ type })])

    renderTab()

    expect(await screen.findByText(label)).toBeVisible()
  })

  it('explains that there are no emails yet', async () => {
    mockApi(() => [])

    renderTab()

    expect(await screen.findByText('Sin correos')).toBeVisible()
  })

  it('offers to retry when the emails cannot be loaded', async () => {
    mockApi(() => {
      throw apiFailure(500, 'internal_error', 'Error')
    })

    renderTab()

    // The query retries a failed server answer twice (1 s and 2 s) before giving up.
    expect(await screen.findByRole('button', { name: 'Reintentar' }, { timeout: 6000 })).toBeVisible()
  }, 10000)
})
