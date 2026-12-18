import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { hotelSessionStore } from '../../shared/auth'
import { apiFailure, mockApi, signInAs } from '../../shared/testing/api-test-helpers'
import { mockMatchMedia } from '../../test/match-media'
import {
  detailApi,
  renderReservationDetail,
  reservationDetail,
  statusChange,
} from './reservation-detail-test-helpers'

describe('ReservationDetailPage', () => {
  beforeEach(() => {
    mockMatchMedia(true)
    signInAs('receptionist')
  })
  afterEach(() => {
    vi.useRealTimers()
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  it('shows the folio, status, guest with a link, origin and balance', async () => {
    mockApi(detailApi({ reservation: () => reservationDetail() }))

    renderReservationDetail()

    expect(await screen.findByRole('heading', { level: 1, name: /R-000044/ })).toBeVisible()
    expect(screen.getAllByText('Pendiente de anticipo')[0]).toBeVisible()
    expect(screen.getByRole('link', { name: 'José Muñoz' })).toHaveAttribute('href', '/huespedes/9')
    expect(screen.getByText('Teléfono')).toBeVisible()
    expect(screen.getByText('Saldo').nextElementSibling).toHaveTextContent('$2,400.00')
  })

  it('shows only the buttons of the actions the API allows', async () => {
    const reservation = reservationDetail({
      status: 'confirmed',
      allowed_actions: ['register_payment', 'check_in', 'cancel', 'rollback_status'],
      rollback_target: 'pending_deposit',
    })
    mockApi(detailApi({ reservation: () => reservation }))

    renderReservationDetail()

    expect(await screen.findByRole('button', { name: 'Registrar pago' })).toBeVisible()
    expect(screen.getByRole('button', { name: 'Regresar estado' })).toBeVisible()
    expect(screen.getByRole('button', { name: 'Cancelar reservación' })).toBeVisible()
    expect(screen.getByRole('button', { name: 'Hacer check-in' })).toBeVisible()
    // Rescheduling was not listed by the API.
    expect(screen.queryByRole('button', { name: 'Reprogramar' })).not.toBeInTheDocument()
    // No-show is not allowed before the check-in day: the API does not list it.
    expect(screen.queryByRole('button', { name: 'Marcar No-show' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Modificar' })).not.toBeInTheDocument()
  })

  it('opens the check-in screen from «Hacer check-in»', async () => {
    const user = userEvent.setup()
    mockApi(
      detailApi({
        reservation: () =>
          reservationDetail({
            status: 'confirmed',
            hold_expires_at: null,
            allowed_actions: ['check_in'],
          }),
      }),
    )
    renderReservationDetail()

    await user.click(await screen.findByRole('button', { name: 'Hacer check-in' }))

    expect(await screen.findByRole('heading', { name: 'Check-in de la reservación' })).toBeVisible()
  })

  it('offers «Check-out» only when the API allows it and opens the check-out screen', async () => {
    const user = userEvent.setup()
    mockApi(
      detailApi({
        reservation: () =>
          reservationDetail({
            status: 'in_house',
            hold_expires_at: null,
            allowed_actions: ['check_out'],
          }),
      }),
    )
    renderReservationDetail()

    await user.click(await screen.findByRole('button', { name: 'Check-out' }))

    expect(await screen.findByRole('heading', { name: 'Check-out de la reservación' })).toBeVisible()
  })

  it('does not offer «Check-out» when the status does not allow it', async () => {
    mockApi(
      detailApi({
        reservation: () =>
          reservationDetail({
            status: 'confirmed',
            hold_expires_at: null,
            allowed_actions: ['check_in'],
          }),
      }),
    )
    renderReservationDetail()

    expect(await screen.findByRole('button', { name: 'Hacer check-in' })).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Check-out' })).not.toBeInTheDocument()
  })

  it('offers «Modificar» when the status allows it and opens the edit screen', async () => {
    const user = userEvent.setup()
    mockApi(
      detailApi({
        reservation: () => reservationDetail({ allowed_actions: ['register_payment', 'modify'] }),
      }),
    )
    renderReservationDetail()

    await user.click(await screen.findByRole('button', { name: 'Modificar' }))

    expect(await screen.findByText('Modificar reservación')).toBeVisible()
    expect(screen.getByTestId('url')).toHaveTextContent('/reservaciones/44/editar')
  })

  it('offers «Reprogramar» when the API allows it and opens the rescheduling screen', async () => {
    const user = userEvent.setup()
    mockApi(
      detailApi({
        reservation: () =>
          reservationDetail({
            status: 'confirmed',
            allowed_actions: ['register_payment', 'reschedule', 'cancel'],
          }),
      }),
    )
    renderReservationDetail()

    await user.click(await screen.findByRole('button', { name: 'Reprogramar' }))

    expect(screen.getByTestId('destination')).toHaveTextContent('/reservaciones/44/reprogramar')
  })

  it.each([
    ['cancelled', []],
    ['no_show', []],
    ['pending_deposit', ['register_payment', 'cancel']],
  ] as const)('a %s reservation offers no rollback (actions: %j)', async (status, actions) => {
    mockApi(
      detailApi({
        reservation: () => reservationDetail({ status, allowed_actions: [...actions], hold_expires_at: null }),
      }),
    )

    renderReservationDetail()

    await screen.findByRole('heading', { level: 1, name: /R-000044/ })
    expect(screen.queryByRole('button', { name: 'Regresar estado' })).not.toBeInTheDocument()
    expect(Boolean(screen.queryByRole('button', { name: 'Registrar pago' }))).toBe(
      actions.some((action) => action === 'register_payment'),
    )
  })

  it('counts down to the end of the hold while the deposit is pending', async () => {
    mockApi(detailApi({ reservation: () => reservationDetail() }))

    renderReservationDetail()

    expect(await screen.findByText(/El apartado vence en/)).toHaveTextContent(/3 h 1\d min|3 h 20 min/)
  })

  it('says the hold expired once the time has passed, and no countdown for other statuses', async () => {
    const api = mockApi(
      detailApi({
        reservation: () =>
          reservationDetail({ hold_expires_at: new Date(Date.now() - 60_000).toISOString() }),
      }),
    )

    const { unmount } = renderReservationDetail()
    expect(await screen.findByText(/El apartado venció/)).toBeVisible()
    unmount()

    api.mockImplementation(
      (async (path: string) =>
        await Promise.resolve(
          detailApi({
            reservation: () =>
              reservationDetail({ status: 'confirmed', hold_expires_at: null, allowed_actions: [] }),
          })(path),
        )) as never,
    )
    renderReservationDetail()
    await screen.findByRole('heading', { level: 1, name: /R-000044/ })
    expect(screen.queryByText(/El apartado/)).not.toBeInTheDocument()
  })

  it('has the four tabs and shows the rooms with their nights first', async () => {
    const user = userEvent.setup()
    mockApi(detailApi({ reservation: () => reservationDetail() }))

    renderReservationDetail()

    const tabs = await screen.findAllByRole('tab')
    expect(tabs.map((tab) => tab.textContent)).toEqual([
      'Habitaciones',
      'Estado de cuenta',
      'Historial de estados',
      'Correos enviados',
    ])
    expect(screen.getByRole('tab', { name: 'Habitaciones' })).toHaveAttribute('aria-selected', 'true')
    const panel = screen.getByRole('tabpanel')
    expect(panel).toHaveAccessibleName('Habitaciones')
    expect(within(panel).getByText('101')).toBeVisible()
    expect(within(panel).getByText('Doble')).toBeVisible()
    expect(within(panel).getByText('Centro')).toBeVisible()
    expect(within(panel).getByText('$1,800.00')).toBeVisible()
    await user.click(within(panel).getByText('2 noches'))
    expect(within(panel).getByText(/10 mar 2026: \$1,000.00 \(incluye 1 persona extra\)/)).toBeVisible()
  })

  it('moves between tabs with the arrow keys', async () => {
    const user = userEvent.setup()
    mockApi(detailApi({ reservation: () => reservationDetail() }))
    renderReservationDetail()
    const first = await screen.findByRole('tab', { name: 'Habitaciones' })

    first.focus()
    await user.keyboard('{ArrowRight}')

    expect(screen.getByRole('tab', { name: 'Estado de cuenta' })).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByRole('tab', { name: 'Estado de cuenta' })).toHaveFocus()
    await user.keyboard('{End}')
    expect(screen.getByRole('tab', { name: 'Correos enviados' })).toHaveAttribute('aria-selected', 'true')
    await user.keyboard('{ArrowRight}')
    expect(screen.getByRole('tab', { name: 'Habitaciones' })).toHaveAttribute('aria-selected', 'true')
  })

  it('shows the account with the payments linked to their receipts', async () => {
    const user = userEvent.setup()
    mockApi(
      detailApi({
        reservation: () =>
          reservationDetail({
            account: {
              lodging_total: '2400.00',
              charges_total: '100.00',
              total: '2500.00',
              deposit_required: '1200.00',
              deposit_paid: '1200.00',
              paid_total: '1200.00',
              balance_due: '1300.00',
            },
            payments: [
              {
                payment_id: 31,
                receipt_number: 'C-000007',
                concept: 'deposit',
                created_at: '2026-03-01T15:30:00Z',
                total: '1200.00',
                methods: ['cash', 'transfer'],
                lines: [
                  { method: 'cash', amount: '700.00' },
                  { method: 'transfer', amount: '500.00' },
                ],
              },
            ],
          }),
      }),
    )
    renderReservationDetail()

    await user.click(await screen.findByRole('tab', { name: 'Estado de cuenta' }))

    const panel = screen.getByRole('tabpanel')
    expect(within(panel).getByText('Total').nextElementSibling).toHaveTextContent('$2,500.00')
    expect(within(panel).getByText('Pagado').nextElementSibling).toHaveTextContent('$1,200.00')
    expect(within(panel).getByText('Saldo').nextElementSibling).toHaveTextContent('$1,300.00')
    expect(within(panel).getByText(/Anticipo requerido/).nextElementSibling).toHaveTextContent('$1,200.00')
    expect(within(panel).getByRole('link', { name: 'C-000007' })).toHaveAttribute('href', '/comprobantes/31')
    expect(within(panel).getByText('Anticipo')).toBeVisible()
    expect(within(panel).getByText('Efectivo, Transferencia')).toBeVisible()
  })

  it('shows the status history marking the rollbacks and the system as author', async () => {
    const user = userEvent.setup()
    mockApi(
      detailApi({
        reservation: () => reservationDetail(),
        history: [
          statusChange(),
          statusChange({
            id: 2,
            from_status: 'confirmed',
            to_status: 'pending_deposit',
            is_rollback: true,
            reason: 'Se cobró a otra reservación',
            changed_by_name: 'Rosa Díaz',
          }),
          statusChange({
            id: 3,
            from_status: 'pending_deposit',
            to_status: 'cancelled',
            reason: 'Venció el apartado sin anticipo',
            changed_by_id: null,
            changed_by_name: null,
            is_system: true,
          }),
        ],
      }),
    )
    renderReservationDetail()

    await user.click(await screen.findByRole('tab', { name: 'Historial de estados' }))

    const table = await screen.findByRole('table', { name: 'Historial de estados' })
    const [, rollback, system] = within(table).getAllByRole('row').slice(1) as HTMLElement[] as [
      HTMLElement,
      HTMLElement,
      HTMLElement,
    ]
    expect(within(rollback).getByText('Regreso de estado')).toBeVisible()
    expect(within(rollback).getByText('Rosa Díaz')).toBeVisible()
    expect(within(rollback).getByText('Se cobró a otra reservación')).toBeVisible()
    expect(within(system).getByText('Sistema')).toBeVisible()
    expect(within(system).queryByText('Regreso de estado')).not.toBeInTheDocument()
    expect(within(system).getByText('Cancelada')).toBeVisible()
  })

  it('shows the emails sent in its tab', async () => {
    const user = userEvent.setup()
    const api = mockApi(detailApi({ reservation: () => reservationDetail() }))
    renderReservationDetail()

    await user.click(await screen.findByRole('tab', { name: 'Correos enviados' }))

    expect(await screen.findByRole('table', { name: 'Correos enviados al huésped' })).toBeVisible()
    expect(api.mock.calls.map(([path]) => path)).toContain('/reservaciones/44/correos')
  })

  it('opens the payment dialog with the deposit from «Registrar pago»', async () => {
    const user = userEvent.setup()
    mockApi(detailApi({ reservation: () => reservationDetail() }))
    renderReservationDetail()

    await user.click(await screen.findByRole('button', { name: 'Registrar pago' }))

    const dialog = await screen.findByRole('dialog', { name: 'Registrar cobro' })
    expect(within(dialog).getByRole('combobox', { name: /Concepto/ })).toHaveValue('deposit')
    expect(within(dialog).getByRole('textbox', { name: /Monto/ })).toHaveValue('1200.00')
  })

  it('opens the payment dialog by itself with ?registrar-anticipo=1 and cleans the URL when it closes', async () => {
    const user = userEvent.setup()
    mockApi(detailApi({ reservation: () => reservationDetail() }))

    renderReservationDetail('?registrar-anticipo=1')

    const dialog = await screen.findByRole('dialog', { name: 'Registrar cobro' })
    expect(within(dialog).getByRole('combobox', { name: /Concepto/ })).toHaveValue('deposit')
    expect(screen.getByTestId('url')).toHaveTextContent('registrar-anticipo=1')
    await user.click(within(dialog).getByRole('button', { name: 'Cancelar' }))
    await waitFor(() => {
      expect(screen.getByTestId('url')).toHaveTextContent(/^\/reservaciones\/44$/)
    })
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('does not open the dialog for ?registrar-anticipo=1 when the status allows no payments', async () => {
    mockApi(
      detailApi({
        reservation: () =>
          reservationDetail({ status: 'cancelled', allowed_actions: [], hold_expires_at: null }),
      }),
    )

    renderReservationDetail('?registrar-anticipo=1')

    await screen.findByRole('heading', { level: 1, name: /R-000044/ })
    await waitFor(() => {
      expect(screen.getByTestId('url')).toHaveTextContent(/^\/reservaciones\/44$/)
    })
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  describe('regresar estado', () => {
    const confirmed = () =>
      reservationDetail({
        status: 'in_house',
        hold_expires_at: null,
        allowed_actions: ['register_payment', 'check_out', 'rollback_status'],
        rollback_target: 'confirmed',
      })

    async function openRollback() {
      const user = userEvent.setup()
      await user.click(await screen.findByRole('button', { name: 'Regresar estado' }))
      const dialog = await screen.findByRole('dialog', { name: 'Regresar estado' })
      return { user, dialog }
    }

    it('names the status it goes back to and asks for the reason and the explicit confirmation', async () => {
      const api = mockApi(detailApi({ reservation: confirmed }))
      renderReservationDetail()

      const { user, dialog } = await openRollback()
      expect(dialog).toHaveTextContent('R-000044 regresará de «En estancia» a «Confirmada»')
      await user.click(within(dialog).getByRole('button', { name: 'Regresar estado' }))

      expect(within(dialog).getByText('Escribe el motivo del regreso de estado')).toBeVisible()
      expect(
        within(dialog).getByText('Marca la casilla para confirmar el regreso de estado'),
      ).toBeVisible()
      expect(api.mock.calls.some(([, init]) => init?.method === 'POST')).toBe(false)
    })

    it('sends the reason with the confirmation and refreshes the reservation', async () => {
      let current = confirmed()
      const api = mockApi(
        detailApi({
          reservation: () => current,
          onPost: () => {
            current = reservationDetail({
              status: 'confirmed',
              hold_expires_at: null,
              allowed_actions: ['check_in', 'rollback_status'],
              rollback_target: 'pending_deposit',
            })
            return current
          },
        }),
      )
      renderReservationDetail()

      const { user, dialog } = await openRollback()
      await user.type(within(dialog).getByRole('textbox', { name: /Motivo/ }), 'Se marcó por error')
      await user.click(within(dialog).getByRole('checkbox'))
      await user.click(within(dialog).getByRole('button', { name: 'Regresar estado' }))

      await waitFor(() => {
        expect(screen.queryByRole('dialog', { name: 'Regresar estado' })).not.toBeInTheDocument()
      })
      const post = api.mock.calls.find(([, init]) => init?.method === 'POST')
      expect(post?.[0]).toBe('/reservaciones/44/regresar-estado')
      expect(post?.[1]?.body).toEqual({
        to_status: 'confirmed',
        reason: 'Se marcó por error',
        confirmed: true,
      })
      expect((await screen.findAllByText('Confirmada'))[0]).toBeVisible()
    })

    it('shows the reason the API refuses next to the field', async () => {
      mockApi(
        detailApi({
          reservation: confirmed,
          onPost: () => {
            throw apiFailure(422, 'validation_error', 'Datos no válidos', {
              reason: ['Escribe el motivo del regreso de estado'],
            })
          },
        }),
      )
      renderReservationDetail()

      const { user, dialog } = await openRollback()
      await user.type(within(dialog).getByRole('textbox', { name: /Motivo/ }), 'x')
      await user.click(within(dialog).getByRole('checkbox'))
      await user.click(within(dialog).getByRole('button', { name: 'Regresar estado' }))

      expect(await within(dialog).findByText('Escribe el motivo del regreso de estado')).toBeVisible()
    })

    it('shows a conflict from the API and keeps the dialog open', async () => {
      mockApi(
        detailApi({
          reservation: confirmed,
          onPost: () => {
            throw apiFailure(409, 'invalid_status_rollback', 'Solo se puede regresar al estado inmediato anterior')
          },
        }),
      )
      renderReservationDetail()

      const { user, dialog } = await openRollback()
      await user.type(within(dialog).getByRole('textbox', { name: /Motivo/ }), 'x')
      await user.click(within(dialog).getByRole('checkbox'))
      await user.click(within(dialog).getByRole('button', { name: 'Regresar estado' }))

      expect(
        await within(dialog).findByText('Solo se puede regresar al estado inmediato anterior'),
      ).toBeVisible()
    })
  })

  it('says the reservation does not exist on a 404', async () => {
    mockApi(() => {
      throw apiFailure(404, 'not_found', 'No se encontró el recurso solicitado')
    })

    renderReservationDetail()

    expect(await screen.findByText('No encontramos la reservación')).toBeVisible()
    expect(screen.getByRole('link', { name: /Reservaciones/ })).toHaveAttribute('href', '/reservaciones')
  })
})
