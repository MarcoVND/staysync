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
} from './reservation-detail-test-helpers'
import type { ReservationDetail } from './reservations-api'

const PAID_ACCOUNT = {
  lodging_total: '2400.00',
  charges_total: '0.00',
  total: '2400.00',
  deposit_required: '1200.00',
  deposit_paid: '1200.00',
  paid_total: '1200.00',
  balance_due: '1200.00',
}

function confirmedReservation(overrides: Partial<ReservationDetail> = {}) {
  return reservationDetail({
    status: 'confirmed',
    hold_expires_at: null,
    allowed_actions: [
      'register_payment',
      'check_in',
      'modify',
      'reschedule',
      'cancel',
      'mark_no_show',
    ],
    account: PAID_ACCOUNT,
    ...overrides,
  })
}

function cancelledReservation() {
  return reservationDetail({
    status: 'cancelled',
    hold_expires_at: null,
    allowed_actions: [],
    cancellation_type: 'guest_request',
    cancelled_at: '2026-03-02T10:00:00Z',
    account: PAID_ACCOUNT,
  })
}

describe('cancel and No-show of a reservation (HU-16)', () => {
  beforeEach(() => {
    mockMatchMedia(true)
    signInAs('receptionist')
  })
  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  describe('cancelar', () => {
    async function openCancel() {
      const user = userEvent.setup()
      await user.click(await screen.findByRole('button', { name: 'Cancelar reservación' }))
      const dialog = await screen.findByRole('dialog', {
        name: 'Cancelar reservación',
      })
      return { user, dialog }
    }

    it('warns that the deposit is not refunded, with the amount paid, and offers to reschedule', async () => {
      mockApi(detailApi({ reservation: () => confirmedReservation() }))
      renderReservationDetail()

      const { dialog } = await openCancel()

      expect(dialog).toHaveTextContent('El anticipo pagado ($1,200.00) no se reembolsa')
      expect(within(dialog).getByRole('button', { name: 'Mejor reprogramar' })).toBeVisible()
      expect(within(dialog).getByRole('textbox', { name: /Motivo/ })).toBeVisible()
      expect(dialog).toHaveTextContent('jose@correo.mx')
    })

    it('shows the required deposit when nothing is paid and offers no rescheduling for a pending reservation', async () => {
      mockApi(detailApi({ reservation: () => reservationDetail() }))
      renderReservationDetail()

      const { dialog } = await openCancel()

      expect(dialog).toHaveTextContent('($1,200.00) no se reembolsa')
      expect(
        within(dialog).queryByRole('button', { name: 'Mejor reprogramar' }),
      ).not.toBeInTheDocument()
    })

    it('goes to the rescheduling screen with «Mejor reprogramar» without cancelling', async () => {
      const api = mockApi(detailApi({ reservation: () => confirmedReservation() }))
      renderReservationDetail()

      const { user, dialog } = await openCancel()
      await user.click(within(dialog).getByRole('button', { name: 'Mejor reprogramar' }))

      expect(await screen.findByText('Reprogramar reservación')).toBeVisible()
      expect(screen.getByTestId('destination')).toHaveTextContent('/reservaciones/44/reprogramar')
      expect(api.mock.calls.some(([, init]) => init?.method === 'POST')).toBe(false)
    })

    it('asks for the explicit confirmation before sending anything', async () => {
      const api = mockApi(detailApi({ reservation: () => confirmedReservation() }))
      renderReservationDetail()

      const { user, dialog } = await openCancel()
      await user.click(within(dialog).getByRole('button', { name: 'Confirmar cancelación' }))

      expect(
        within(dialog).getByText('Marca la casilla para confirmar la cancelación'),
      ).toBeVisible()
      expect(api.mock.calls.some(([, init]) => init?.method === 'POST')).toBe(false)
    })

    it('sends the confirmation and the reason, refreshes the reservation and tells the guest was emailed', async () => {
      let current = confirmedReservation()
      const api = mockApi(
        detailApi({
          reservation: () => current,
          onPost: () => {
            current = cancelledReservation()
            return { reservation: current, guest_notified: true }
          },
        }),
      )
      renderReservationDetail()

      const { user, dialog } = await openCancel()
      await user.type(
        within(dialog).getByRole('textbox', { name: /Motivo/ }),
        '  Cambió de planes ',
      )
      await user.click(within(dialog).getByRole('checkbox'))
      await user.click(within(dialog).getByRole('button', { name: 'Confirmar cancelación' }))

      await waitFor(() => {
        expect(
          screen.queryByRole('dialog', { name: 'Cancelar reservación' }),
        ).not.toBeInTheDocument()
      })
      const post = api.mock.calls.find(([, init]) => init?.method === 'POST')
      expect(post?.[0]).toBe('/reservaciones/44/cancelar')
      expect(post?.[1]?.body).toEqual({
        confirmed: true,
        reason: 'Cambió de planes',
      })
      // The toast is announced twice (its own text and the screen-reader live region Radix adds a
      // moment later), so the text may match one or two elements depending on timing.
      expect((await screen.findAllByText('La reservación R-000044 se canceló'))[0]).toBeVisible()
      expect((await screen.findAllByText(/se avisó al huésped por correo/))[0]).toBeVisible()
      await waitFor(() => {
        expect(
          screen.queryByRole('button', { name: 'Cancelar reservación' }),
        ).not.toBeInTheDocument()
      })
    })

    it('warns when the guest has no email and omits an empty reason', async () => {
      let current = confirmedReservation({ guest_email: null })
      const api = mockApi(
        detailApi({
          reservation: () => current,
          onPost: () => {
            current = cancelledReservation()
            return { reservation: current, guest_notified: false }
          },
        }),
      )
      renderReservationDetail()

      const { user, dialog } = await openCancel()
      expect(dialog).toHaveTextContent('El huésped no tiene correo')
      await user.click(within(dialog).getByRole('checkbox'))
      await user.click(within(dialog).getByRole('button', { name: 'Confirmar cancelación' }))

      expect((await screen.findAllByText(/avísale por otro medio/))[0]).toBeVisible()
      const post = api.mock.calls.find(([, init]) => init?.method === 'POST')
      expect(post?.[1]?.body).toEqual({ confirmed: true })
    })

    it('shows the message of the API when the status no longer allows it', async () => {
      mockApi(
        detailApi({
          reservation: () => confirmedReservation(),
          onPost: () => {
            throw apiFailure(
              409,
              'reservation_not_cancellable',
              'Una reservación «En estancia» no se puede cancelar',
            )
          },
        }),
      )
      renderReservationDetail()

      const { user, dialog } = await openCancel()
      await user.click(within(dialog).getByRole('checkbox'))
      await user.click(within(dialog).getByRole('button', { name: 'Confirmar cancelación' }))

      expect(
        await within(dialog).findByText('Una reservación «En estancia» no se puede cancelar'),
      ).toBeVisible()
    })

    it('offers no cancel button when the API does not allow it', async () => {
      mockApi(detailApi({ reservation: () => cancelledReservation() }))
      renderReservationDetail()

      await screen.findByRole('heading', { level: 1, name: /R-000044/ })

      expect(screen.queryByRole('button', { name: 'Cancelar reservación' })).not.toBeInTheDocument()
      expect(screen.queryByRole('button', { name: 'Marcar No-show' })).not.toBeInTheDocument()
      expect(screen.getByText(/a petición del huésped/)).toBeVisible()
    })
  })

  describe('marcar No-show', () => {
    async function openNoShow() {
      const user = userEvent.setup()
      await user.click(await screen.findByRole('button', { name: 'Marcar No-show' }))
      const dialog = await screen.findByRole('dialog', {
        name: 'Marcar No-show',
      })
      return { user, dialog }
    }

    it('is offered only when the API allows it', async () => {
      mockApi(
        detailApi({
          reservation: () => confirmedReservation({ allowed_actions: ['check_in', 'cancel'] }),
        }),
      )
      renderReservationDetail()

      await screen.findByRole('button', { name: 'Cancelar reservación' })

      expect(screen.queryByRole('button', { name: 'Marcar No-show' })).not.toBeInTheDocument()
    })

    it('asks for the confirmation, then marks it, refreshes the reservation and says the rooms are free', async () => {
      let current = confirmedReservation()
      const api = mockApi(
        detailApi({
          reservation: () => current,
          onPost: () => {
            current = reservationDetail({
              status: 'no_show',
              hold_expires_at: null,
              allowed_actions: [],
              account: PAID_ACCOUNT,
            })
            return { reservation: current, guest_notified: false }
          },
        }),
      )
      renderReservationDetail()

      const { user, dialog } = await openNoShow()
      expect(dialog).toHaveTextContent('no se borra ni se reembolsa')
      await user.click(within(dialog).getByRole('button', { name: 'Confirmar No-show' }))
      expect(within(dialog).getByText('Marca la casilla para confirmar el No-show')).toBeVisible()
      expect(api.mock.calls.some(([, init]) => init?.method === 'POST')).toBe(false)

      await user.click(within(dialog).getByRole('checkbox'))
      await user.click(within(dialog).getByRole('button', { name: 'Confirmar No-show' }))

      await waitFor(() => {
        expect(screen.queryByRole('dialog', { name: 'Marcar No-show' })).not.toBeInTheDocument()
      })
      const post = api.mock.calls.find(([, init]) => init?.method === 'POST')
      expect(post?.[0]).toBe('/reservaciones/44/no-show')
      expect(post?.[1]?.body).toEqual({ confirmed: true })
      expect(
        (await screen.findAllByText('La reservación R-000044 se marcó como No-show'))[0],
      ).toBeVisible()
      await waitFor(() => {
        expect(screen.queryByRole('button', { name: 'Marcar No-show' })).not.toBeInTheDocument()
      })
    })

    it('shows the message of the API when it is too early', async () => {
      mockApi(
        detailApi({
          reservation: () => confirmedReservation(),
          onPost: () => {
            throw apiFailure(
              409,
              'no_show_too_early',
              'Solo se puede marcar No-show desde el día de entrada de la reservación',
            )
          },
        }),
      )
      renderReservationDetail()

      const { user, dialog } = await openNoShow()
      await user.click(within(dialog).getByRole('checkbox'))
      await user.click(within(dialog).getByRole('button', { name: 'Confirmar No-show' }))

      expect(
        await within(dialog).findByText(
          'Solo se puede marcar No-show desde el día de entrada de la reservación',
        ),
      ).toBeVisible()
    })
  })
})
