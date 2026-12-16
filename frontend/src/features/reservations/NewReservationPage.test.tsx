import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { hotelSessionStore } from '../../shared/auth'
import { mockApi, signInAs } from '../../shared/testing/api-test-helpers'
import {
  created,
  guest,
  HOLD_EXPIRES_AT,
  NEW_RESERVATION_URL,
  quoteFor,
  renderWizard,
  reservationsApi,
  ROOM_101,
  ROOM_102,
  roomTakenError,
} from './reservations-test-helpers'

const QUOTE_FOR_TWO = quoteFor([
  { room: ROOM_101, guests: 2 },
  { room: ROOM_102, guests: 2 },
])

function postedTo(api: ReturnType<typeof mockApi>, path: string): unknown[] {
  return api.mock.calls
    .filter(([requested, init]) => requested === path && (init as { method?: string } | undefined)?.method === 'POST')
    .map(([, init]) => (init as { body: unknown }).body)
}

async function goToGuestStep(user: ReturnType<typeof userEvent.setup>) {
  await screen.findByRole('checkbox', { name: '101', checked: true })
  await user.click(screen.getByRole('button', { name: 'Continuar' }))
  await screen.findByRole('heading', { name: 'Huésped y origen' })
}

describe('NewReservationPage', () => {
  beforeEach(() => {
    signInAs('receptionist')
  })
  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  describe('step 1: rooms, dates and people', () => {
    it('opens with the stay and the rooms that the availability screen chose', async () => {
      mockApi(reservationsApi({ free: [ROOM_101, ROOM_102], guests: [] }))

      renderWizard()

      expect(await screen.findByRole('checkbox', { name: '101', checked: true })).toBeVisible()
      expect(screen.getByRole('checkbox', { name: '102', checked: true })).toBeVisible()
      expect(screen.getByRole('button', { name: 'Llegada y salida' })).toHaveTextContent(
        '10 mar 2026 – 13 mar 2026',
      )
      expect(screen.getByLabelText('Personas en la habitación 101')).toHaveValue(2)
      expect(screen.getByText('Total: 2 habitaciones, 4 personas.')).toBeVisible()
      expect(screen.getByRole('listitem', { current: 'step' })).toHaveTextContent('Habitaciones y fechas')
    })

    it('asks for the dates when none come in the address', async () => {
      mockApi(reservationsApi({ free: [], guests: [] }))

      renderWizard('/reservaciones/nueva')

      expect(await screen.findByText('Elige las fechas para ver las habitaciones libres.')).toBeVisible()
      expect(screen.getByRole('button', { name: 'Continuar' })).toBeDisabled()
    })

    it('warns when the people exceed the included capacity but still lets the receptionist continue', async () => {
      const user = userEvent.setup()
      mockApi(reservationsApi({ free: [ROOM_101, ROOM_102], guests: [] }))
      renderWizard('/reservaciones/nueva?llegada=2026-03-10&salida=2026-03-13&habitaciones=1&personas=2')
      const people = await screen.findByLabelText('Personas en la habitación 101')

      await user.clear(people)
      await user.type(people, '3')

      expect(
        screen.getByText(
          'Se rebasa la capacidad incluida (2): se cobrará 1 persona extra por noche.',
        ),
      ).toBeVisible()
      expect(screen.getByRole('button', { name: 'Continuar' })).toBeEnabled()
    })

    it('blocks when the people exceed the maximum capacity', async () => {
      const user = userEvent.setup()
      mockApi(reservationsApi({ free: [ROOM_101, ROOM_102], guests: [] }))
      renderWizard('/reservaciones/nueva?llegada=2026-03-10&salida=2026-03-13&habitaciones=1&personas=2')
      const people = await screen.findByLabelText('Personas en la habitación 101')

      await user.clear(people)
      await user.type(people, '5')

      expect(screen.getByText('La habitación 101 admite máximo 4 personas.')).toBeVisible()
      expect(screen.getByRole('button', { name: 'Continuar' })).toBeDisabled()
    })

    it('blocks until every room has at least one person', async () => {
      const user = userEvent.setup()
      mockApi(reservationsApi({ free: [ROOM_101], guests: [] }))
      renderWizard('/reservaciones/nueva?llegada=2026-03-10&salida=2026-03-13&habitaciones=1&personas=2')

      await user.clear(await screen.findByLabelText('Personas en la habitación 101'))

      expect(screen.getByText('Indica al menos una persona.')).toBeVisible()
      expect(screen.getByRole('button', { name: 'Continuar' })).toBeDisabled()
    })

    it('flags a chosen room that is no longer free and does not let continue until it is removed', async () => {
      const user = userEvent.setup()
      mockApi(reservationsApi({ free: [ROOM_102], guests: [] }))

      renderWizard()

      expect(await screen.findByText('Ya no está libre para estas fechas. Quítala o cambia las fechas.')).toBeVisible()
      expect(screen.getByRole('button', { name: 'Continuar' })).toBeDisabled()

      await user.click(screen.getByRole('button', { name: 'Quitar la habitación 1' }))

      expect(screen.getByRole('button', { name: 'Continuar' })).toBeEnabled()
    })
  })

  describe('step 2: guest and source', () => {
    it('searches while typing, ignoring case and accents, and reuses the chosen guest', async () => {
      const user = userEvent.setup()
      const api = mockApi(
        reservationsApi({
          free: [ROOM_101, ROOM_102],
          guests: [guest(), guest({ id: 10, full_name: 'Lucía Pérez', email: null })],
          onQuote: () => QUOTE_FOR_TWO,
        }),
      )
      renderWizard()
      await goToGuestStep(user)

      await user.type(screen.getByLabelText('Buscar huésped'), 'JOSE')

      await user.click(await screen.findByRole('button', { name: /José Muñoz/ }))
      expect(api.mock.calls.map(([path]) => String(path))).toContain('/huespedes?q=JOSE')
      expect(screen.getByText(/5512345678 · jose@correo.mx · Puebla/)).toBeVisible()

      await user.selectOptions(screen.getByLabelText(/Origen de la reservación/), 'phone')
      await user.click(screen.getByRole('button', { name: 'Continuar' }))

      await screen.findByRole('heading', { name: 'Resumen de la reservación' })
      expect(postedTo(api, '/reservaciones/cotizar')).toEqual([
        {
          check_in: '2026-03-10',
          check_out: '2026-03-13',
          rooms: [
            { room_id: 1, guests: 2 },
            { room_id: 2, guests: 2 },
          ],
        },
      ])
    })

    it('says so when the search finds nobody and when the chosen guest has no email', async () => {
      const user = userEvent.setup()
      mockApi(
        reservationsApi({
          free: [ROOM_101, ROOM_102],
          guests: [guest({ id: 10, full_name: 'Lucía Pérez', email: null })],
        }),
      )
      renderWizard()
      await goToGuestStep(user)
      const search = screen.getByLabelText('Buscar huésped')

      await user.type(search, 'nadie')
      expect(await screen.findByText(/No encontramos huéspedes/)).toBeVisible()

      await user.clear(search)
      await user.type(search, 'lucia')
      await user.click(await screen.findByRole('button', { name: /Lucía Pérez/ }))
      expect(screen.getByText('Sin correo: el comprobante se entregará impreso.')).toBeVisible()
    })

    it('does not continue without an origin', async () => {
      const user = userEvent.setup()
      const api = mockApi(
        reservationsApi({ free: [ROOM_101, ROOM_102], guests: [guest()], onQuote: () => QUOTE_FOR_TWO }),
      )
      renderWizard()
      await goToGuestStep(user)
      await user.type(screen.getByLabelText('Buscar huésped'), 'jose')
      await user.click(await screen.findByRole('button', { name: /José Muñoz/ }))

      await user.click(screen.getByRole('button', { name: 'Continuar' }))

      expect(await screen.findByText('Elige cómo llegó la reservación')).toBeVisible()
      expect(postedTo(api, '/reservaciones/cotizar')).toEqual([])
    })

    it('captures a new guest, validates it and warns that without email the receipt is printed', async () => {
      const user = userEvent.setup()
      const api = mockApi(
        reservationsApi({ free: [ROOM_101, ROOM_102], guests: [], onQuote: () => QUOTE_FOR_TWO }),
      )
      renderWizard()
      await goToGuestStep(user)
      await user.click(screen.getByRole('button', { name: 'Huésped nuevo' }))
      expect(screen.getByText('Sin correo: el comprobante se entregará impreso.')).toBeVisible()
      await user.selectOptions(screen.getByLabelText(/Origen de la reservación/), 'walk_in')

      await user.click(screen.getByRole('button', { name: 'Continuar' }))
      expect(await screen.findByText('Escribe el nombre del huésped')).toBeVisible()
      expect(screen.getByText('Escribe el teléfono del huésped')).toBeVisible()

      await user.type(screen.getByLabelText(/Nombre completo/), 'Ana Ruiz')
      await user.type(screen.getByLabelText(/Teléfono/), '55 9876 5432')
      await user.type(screen.getByLabelText('Correo electrónico'), 'ana@correo.mx')
      expect(screen.queryByText('Sin correo: el comprobante se entregará impreso.')).not.toBeInTheDocument()
      await user.click(screen.getByRole('button', { name: 'Continuar' }))

      await screen.findByRole('heading', { name: 'Resumen de la reservación' })
      expect(postedTo(api, '/reservaciones/cotizar')).toHaveLength(1)
    })

    it('keeps what was typed when going back and forth', async () => {
      const user = userEvent.setup()
      mockApi(reservationsApi({ free: [ROOM_101, ROOM_102], guests: [] }))
      renderWizard()
      await goToGuestStep(user)
      await user.click(screen.getByRole('button', { name: 'Huésped nuevo' }))
      await user.type(screen.getByLabelText(/Nombre completo/), 'Ana Ruiz')

      await user.click(screen.getByRole('button', { name: 'Atrás' }))
      await screen.findByRole('heading', { name: 'Habitaciones, fechas y personas' })
      await user.click(screen.getByRole('button', { name: 'Continuar' }))

      expect(await screen.findByLabelText(/Nombre completo/)).toHaveValue('Ana Ruiz')
    })
  })

  describe('step 3: summary and creation', () => {
    async function reachSummary(user: ReturnType<typeof userEvent.setup>) {
      await goToGuestStep(user)
      await user.type(screen.getByLabelText('Buscar huésped'), 'jose')
      await user.click(await screen.findByRole('button', { name: /José Muñoz/ }))
      await user.selectOptions(screen.getByLabelText(/Origen de la reservación/), 'phone')
      await user.click(screen.getByRole('button', { name: 'Continuar' }))
      await screen.findByRole('heading', { name: 'Resumen de la reservación' })
    }

    it('shows the quote of the API: rooms, nights, total, deposit and when the hold ends', async () => {
      const user = userEvent.setup()
      const quote = quoteFor([
        { room: ROOM_101, guests: 3 },
        { room: ROOM_102, guests: 2 },
      ])
      mockApi(
        reservationsApi({
          free: [ROOM_101, ROOM_102],
          guests: [guest()],
          onQuote: () => quote,
        }),
      )
      renderWizard()
      await reachSummary(user)

      const room101 = screen.getByRole('table', { name: 'Noches de la habitación 101' })
      expect(within(room101).getAllByRole('row')).toHaveLength(4) // header and three nights
      expect(within(room101).getAllByText('1 × $150.00')).toHaveLength(3)
      expect(screen.getByRole('table', { name: 'Noches de la habitación 102' })).toBeVisible()
      expect(screen.getByText('Rebasa la capacidad incluida (2): 1 persona extra por noche.')).toBeVisible()
      expect(screen.getByText('$5,250.00')).toBeVisible() // total
      expect(screen.getByText('$2,625.00')).toBeVisible() // 50 % deposit
      expect(screen.getByText('Anticipo (50 %)')).toBeVisible()
      expect(screen.getByText(/2 mar 2026, 09:00/)).toBeVisible() // 15:00Z in Mexico City
      expect(HOLD_EXPIRES_AT).toBeTruthy()
      expect(screen.getByText('José Muñoz')).toBeVisible()
    })

    it('creates the reservation and shows the folio, the status and the deposit with the next actions', async () => {
      const user = userEvent.setup()
      const api = mockApi(
        reservationsApi({
          free: [ROOM_101, ROOM_102],
          guests: [guest()],
          onQuote: () => QUOTE_FOR_TWO,
          onCreate: () => created(QUOTE_FOR_TWO),
        }),
      )
      renderWizard()
      await reachSummary(user)

      await user.click(screen.getByRole('button', { name: 'Crear reservación' }))

      await screen.findByRole('heading', { name: 'Reservación creada' })
      expect(screen.getByText('R-000044')).toBeVisible()
      expect(screen.getByText('Pendiente de anticipo')).toBeVisible()
      expect(screen.getByText('$2,400.00')).toBeVisible()
      expect(postedTo(api, '/reservaciones')).toEqual([
        {
          check_in: '2026-03-10',
          check_out: '2026-03-13',
          rooms: [
            { room_id: 1, guests: 2 },
            { room_id: 2, guests: 2 },
          ],
          source: 'phone',
          guest_id: 9,
        },
      ])

      await user.click(screen.getByRole('button', { name: 'Registrar anticipo ahora' }))

      const dialog = await screen.findByRole('dialog', { name: 'Registrar cobro' })
      expect(within(dialog).getByRole('combobox', { name: /Concepto/ })).toHaveValue('deposit')
      expect(within(dialog).getByRole('textbox', { name: /Monto/ })).toHaveValue('2400.00')
      expect(within(dialog).getByText(/la reservación pasará a/)).toBeVisible()
    })

    it('opens the reservation from the success screen without asking to confirm', async () => {
      const user = userEvent.setup()
      mockApi(
        reservationsApi({
          free: [ROOM_101, ROOM_102],
          guests: [guest()],
          onQuote: () => QUOTE_FOR_TWO,
          onCreate: () => created(QUOTE_FOR_TWO),
        }),
      )
      const router = renderWizard()
      await reachSummary(user)
      await user.click(screen.getByRole('button', { name: 'Crear reservación' }))
      await screen.findByRole('heading', { name: 'Reservación creada' })

      await user.click(screen.getByRole('button', { name: 'Ver reservación' }))

      await waitFor(() => {
        expect(router.state.location.pathname).toBe('/reservaciones/44')
      })
      expect(screen.queryByText('¿Salir de la reservación?')).not.toBeInTheDocument()
    })

    it('tells that the receipt will be printed when the guest has no email', async () => {
      const user = userEvent.setup()
      const noEmail = { email: null }
      mockApi(
        reservationsApi({
          free: [ROOM_101, ROOM_102],
          guests: [guest(noEmail)],
          onQuote: () => QUOTE_FOR_TWO,
          onCreate: () => created(QUOTE_FOR_TWO, noEmail),
        }),
      )
      renderWizard()
      await reachSummary(user)
      expect(screen.getByText('Sin correo: el comprobante se entregará impreso.')).toBeVisible()

      await user.click(screen.getByRole('button', { name: 'Crear reservación' }))

      await screen.findByRole('heading', { name: 'Reservación creada' })
      expect(screen.getByText('Sin correo: el comprobante se entregará impreso.')).toBeVisible()
    })

    it('goes back to step 1 keeping what was captured when a room was taken first (409)', async () => {
      const user = userEvent.setup()
      let free = [ROOM_101, ROOM_102]
      mockApi((path, init) =>
        reservationsApi({
          free,
          guests: [guest()],
          onQuote: () => QUOTE_FOR_TWO,
          onCreate: () => {
            free = [ROOM_102] // someone took the room 101 a moment before
            throw roomTakenError()
          },
        })(path, init),
      )
      renderWizard()
      await reachSummary(user)

      await user.click(screen.getByRole('button', { name: 'Crear reservación' }))

      expect(await screen.findByRole('heading', { name: 'Habitaciones, fechas y personas' })).toBeVisible()
      expect(await screen.findByText('Cambió la disponibilidad')).toBeVisible()
      expect(
        screen.getByText(/Otra reservación tomó una de las habitaciones/),
      ).toBeVisible()
      // The dates and the other room are kept; the taken one is flagged.
      expect(screen.getByRole('button', { name: 'Llegada y salida' })).toHaveTextContent(
        '10 mar 2026 – 13 mar 2026',
      )
      expect(await screen.findByRole('checkbox', { name: '102', checked: true })).toBeVisible()
      expect(
        await screen.findByText('Ya no está libre para estas fechas. Quítala o cambia las fechas.'),
      ).toBeVisible()

      // The guest and the origin captured in step 2 are still there.
      await user.click(screen.getByRole('button', { name: 'Quitar la habitación 101' }))
      await user.click(screen.getByRole('button', { name: 'Continuar' }))
      expect(await screen.findByText('José Muñoz')).toBeVisible()
      expect(screen.getByLabelText(/Origen de la reservación/)).toHaveValue('phone')
    })

    it('also goes back to step 1 when the quote itself finds a room taken', async () => {
      const user = userEvent.setup()
      mockApi(
        reservationsApi({
          free: [ROOM_101, ROOM_102],
          guests: [guest()],
          onQuote: () => {
            throw roomTakenError()
          },
        }),
      )
      renderWizard()
      await goToGuestStep(user)
      await user.type(screen.getByLabelText('Buscar huésped'), 'jose')
      await user.click(await screen.findByRole('button', { name: /José Muñoz/ }))
      await user.selectOptions(screen.getByLabelText(/Origen de la reservación/), 'phone')

      await user.click(screen.getByRole('button', { name: 'Continuar' }))

      expect(await screen.findByRole('heading', { name: 'Habitaciones, fechas y personas' })).toBeVisible()
      expect(await screen.findByText('Cambió la disponibilidad')).toBeVisible()
      expect(screen.getByLabelText('Personas en la habitación 102')).toHaveValue(2)
    })
  })

  describe('leaving in the middle', () => {
    it('does not ask when nothing was changed', async () => {
      const user = userEvent.setup()
      mockApi(reservationsApi({ free: [ROOM_101, ROOM_102], guests: [] }))
      const router = renderWizard()
      await screen.findByRole('checkbox', { name: '101', checked: true })

      await user.click(screen.getByRole('link', { name: 'Ir a disponibilidad' }))

      await waitFor(() => {
        expect(router.state.location.pathname).toBe('/disponibilidad')
      })
    })

    it('asks to confirm, and stays when the receptionist keeps editing', async () => {
      const user = userEvent.setup()
      mockApi(reservationsApi({ free: [ROOM_101, ROOM_102], guests: [] }))
      const router = renderWizard()
      await user.click(await screen.findByRole('checkbox', { name: '102', checked: true }))

      await user.click(screen.getByRole('link', { name: 'Ir a disponibilidad' }))
      const dialog = await screen.findByRole('dialog', { name: '¿Salir de la reservación?' })
      await user.click(within(dialog).getByRole('button', { name: 'Seguir editando' }))

      await waitFor(() => {
        expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
      })
      expect(router.state.location.pathname).toBe('/reservaciones/nueva')
      expect(screen.getByRole('checkbox', { name: '101', checked: true })).toBeVisible()
    })

    it('leaves when the receptionist confirms', async () => {
      const user = userEvent.setup()
      mockApi(reservationsApi({ free: [ROOM_101, ROOM_102], guests: [] }))
      const router = renderWizard()
      await user.click(await screen.findByRole('checkbox', { name: '102', checked: true }))

      await user.click(screen.getByRole('link', { name: 'Ir a disponibilidad' }))
      const dialog = await screen.findByRole('dialog', { name: '¿Salir de la reservación?' })
      await user.click(within(dialog).getByRole('button', { name: 'Salir' }))

      await waitFor(() => {
        expect(router.state.location.pathname).toBe('/disponibilidad')
      })
    })

    it('warns before the browser tab is closed only while there is something to lose', async () => {
      const user = userEvent.setup()
      mockApi(reservationsApi({ free: [ROOM_101, ROOM_102], guests: [] }))
      renderWizard()
      await user.click(await screen.findByRole('checkbox', { name: '102', checked: true }))

      const dirtyEvent = new Event('beforeunload', { cancelable: true })
      window.dispatchEvent(dirtyEvent)

      expect(dirtyEvent.defaultPrevented).toBe(true)
    })

    it('does not warn before closing the tab when nothing was changed', async () => {
      mockApi(reservationsApi({ free: [ROOM_101, ROOM_102], guests: [] }))
      renderWizard(NEW_RESERVATION_URL)
      await screen.findByRole('checkbox', { name: '101', checked: true })

      const pristineEvent = new Event('beforeunload', { cancelable: true })
      window.dispatchEvent(pristineEvent)

      expect(pristineEvent.defaultPrevented).toBe(false)
    })
  })
})
