import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { hotelSessionStore } from '../../shared/auth'
import { apiFailure, mockApi, signInAs } from '../../shared/testing/api-test-helpers'
import { mockMatchMedia } from '../../test/match-media'
import { Component as AvailabilityPage } from './AvailabilityPage'
import {
  availabilityApi,
  availableRoom,
  calendarBooking,
  calendarRoom,
  DEFAULT_CHECK_OUT,
  renderWithProviders,
  TODAY_ISO,
} from './availability-test-helpers'

const R101 = availableRoom({ id: 1, code: '101' })
const R102 = availableRoom({
  id: 2,
  code: '102',
  room_type: { id: 2, name: 'Loft', category: 'apartment' },
  max_capacity: 1,
  included_capacity: 1,
  nightly_rate: '1100.00',
  estimated_total: '15400.00',
})
const TORRE_201 = availableRoom({ id: 3, code: '201', location: { id: 2, name: 'Torre Norte' } })

const CALENDAR = [
  {
    id: 1,
    name: 'Centro',
    rooms: [
      calendarRoom({ id: 1, code: '101' }),
      calendarRoom({
        id: 2,
        code: '102',
        bookings: [calendarBooking()],
      }),
    ],
  },
  {
    id: 2,
    name: 'Torre Norte',
    rooms: [
      calendarRoom({ id: 3, code: '201' }),
      calendarRoom({ id: 4, code: '202', status: 'out_of_service', is_out_of_service: true }),
    ],
  },
]

function availabilityRequests(api: ReturnType<typeof mockApi>): string[] {
  return api.mock.calls.map(([path]) => String(path)).filter((path) => path.startsWith('/disponibilidad'))
}

describe('AvailabilityPage', () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date(`${TODAY_ISO}T18:00:00Z`))
    signInAs('receptionist')
  })
  afterEach(() => {
    vi.useRealTimers()
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  describe('on a phone', () => {
    it('opens as a list of the free rooms of the next 14 nights, with type, capacity, rate and total', async () => {
      const api = mockApi(availabilityApi({ free: [R101, R102] }))

      renderWithProviders(<AvailabilityPage />)

      expect(screen.getByRole('heading', { level: 1, name: 'Disponibilidad' })).toBeInTheDocument()
      const list = await screen.findByRole('list', { name: 'Habitaciones libres' })
      const cards = within(list).getAllByRole('listitem')
      expect(cards).toHaveLength(2)
      const [first, second] = cards as [HTMLElement, HTMLElement]
      expect(within(first).getByText('Doble')).toBeInTheDocument()
      expect(within(first).getByText('Hasta 4 personas (2 incluidas)')).toBeInTheDocument()
      expect(within(first).getByText('$800.00')).toBeInTheDocument()
      expect(within(first).getByText('$11,200.00')).toBeInTheDocument()
      expect(within(second).getByText('Departamento')).toBeInTheDocument()
      expect(within(second).getByText('Hasta 1 persona (1 incluidas)')).toBeInTheDocument()
      expect(availabilityRequests(api)).toEqual([
        `/disponibilidad?check_in=${TODAY_ISO}&check_out=${DEFAULT_CHECK_OUT}&guests=1`,
      ])
      expect(api.mock.calls.some(([path]) => String(path).startsWith('/calendario'))).toBe(false)
    })

    it('explains when there are no free rooms', async () => {
      mockApi(availabilityApi({ free: [] }))

      renderWithProviders(<AvailabilityPage />)

      expect(await screen.findByText('No hay habitaciones libres')).toBeInTheDocument()
      expect(screen.queryByRole('button', { name: 'Crear reservación' })).not.toBeInTheDocument()
    })

    it('offers to retry when the request fails', async () => {
      const user = userEvent.setup()
      const handler = availabilityApi({ free: [R101] })
      let failing = true
      mockApi((path, init) => {
        if (failing && path.startsWith('/disponibilidad')) throw apiFailure(500, 'server_error', 'Falló')
        return handler(path, init)
      })

      renderWithProviders(<AvailabilityPage />)
      await screen.findByText('No se pudo cargar la información')
      failing = false
      await user.click(screen.getByRole('button', { name: 'Reintentar' }))

      expect(await screen.findByRole('list', { name: 'Habitaciones libres' })).toBeInTheDocument()
    })

    it('asks again when the people, the location or the type change', async () => {
      const user = userEvent.setup()
      const api = mockApi(availabilityApi({ free: [R101] }))
      renderWithProviders(<AvailabilityPage />)
      await screen.findByRole('list', { name: 'Habitaciones libres' })

      const people = screen.getByLabelText('Personas')
      await user.clear(people)
      await user.type(people, '3')
      await user.selectOptions(await screen.findByLabelText('Locación'), 'Torre Norte')
      await user.selectOptions(screen.getByLabelText('Tipo de habitación'), 'Loft · Departamento')

      await waitFor(() => {
        expect(availabilityRequests(api).at(-1)).toBe(
          `/disponibilidad?check_in=${TODAY_ISO}&check_out=${DEFAULT_CHECK_OUT}&guests=3&location_id=2&room_type_id=2`,
        )
      })
    })

    it('does not ask while the number of people is invalid', async () => {
      const user = userEvent.setup()
      const api = mockApi(availabilityApi({ free: [R101] }))
      renderWithProviders(<AvailabilityPage />)
      await screen.findByRole('list', { name: 'Habitaciones libres' })
      const requestsBefore = availabilityRequests(api).length

      const people = screen.getByLabelText('Personas')
      await user.clear(people)
      await user.type(people, '0')

      expect(await screen.findByText('Indica al menos una persona.')).toBeInTheDocument()
      expect(availabilityRequests(api)).toHaveLength(requestsBefore)
    })

    it('selects rooms and opens the wizard with the dates, the rooms and the people', async () => {
      const user = userEvent.setup()
      mockApi(availabilityApi({ free: [R101, R102, TORRE_201] }))
      renderWithProviders(<AvailabilityPage />)
      await screen.findByRole('list', { name: 'Habitaciones libres' })
      expect(screen.queryByRole('button', { name: 'Crear reservación' })).not.toBeInTheDocument()

      const people = screen.getByLabelText('Personas')
      await user.clear(people)
      await user.type(people, '2')
      await user.click(await screen.findByRole('checkbox', { name: '101' }))
      await user.click(screen.getByRole('checkbox', { name: '201' }))

      expect(screen.getByText('2 habitaciones seleccionadas')).toBeInTheDocument()
      await user.click(screen.getByRole('button', { name: 'Crear reservación' }))

      expect(await screen.findByRole('heading', { name: 'Nueva reservación' })).toBeInTheDocument()
      expect(screen.getByTestId('destination')).toHaveTextContent(
        `/reservaciones/nueva?llegada=${TODAY_ISO}&salida=${DEFAULT_CHECK_OUT}&habitaciones=1%2C3&personas=2`,
      )
    })

    it('can unselect a room with the keyboard', async () => {
      const user = userEvent.setup()
      mockApi(availabilityApi({ free: [R101] }))
      renderWithProviders(<AvailabilityPage />)
      const checkbox = await screen.findByRole('checkbox', { name: '101' })

      checkbox.focus()
      await user.keyboard(' ')
      expect(screen.getByText('1 habitación seleccionada')).toBeInTheDocument()
      await user.keyboard(' ')

      expect(checkbox).not.toBeChecked()
      expect(screen.queryByRole('button', { name: 'Crear reservación' })).not.toBeInTheDocument()
    })

    it('can switch to the calendar, which scrolls sideways', async () => {
      const user = userEvent.setup()
      const api = mockApi(availabilityApi({ free: [R101], calendar: CALENDAR }))
      renderWithProviders(<AvailabilityPage />)
      await screen.findByRole('list', { name: 'Habitaciones libres' })

      await user.click(screen.getByRole('button', { name: 'Calendario' }))

      expect(await screen.findByRole('region', { name: 'Calendario de habitaciones' })).toBeInTheDocument()
      expect(screen.queryByRole('list', { name: 'Habitaciones libres' })).not.toBeInTheDocument()
      expect(api).toHaveBeenCalledWith(`/calendario?check_in=${TODAY_ISO}&check_out=${DEFAULT_CHECK_OUT}`)
    })
  })

  describe('on a computer', () => {
    beforeEach(() => {
      mockMatchMedia(true)
    })

    it('opens as a calendar by location, a column per night, with every room', async () => {
      const api = mockApi(availabilityApi({ free: [R101, TORRE_201], calendar: CALENDAR }))

      renderWithProviders(<AvailabilityPage />)

      const table = await screen.findByRole('table')
      expect(within(table).getAllByRole('columnheader')).toHaveLength(15) // «Habitación» + 14 nights
      expect(within(table).getByRole('rowheader', { name: 'Centro' })).toBeInTheDocument()
      expect(within(table).getByRole('rowheader', { name: 'Torre Norte' })).toBeInTheDocument()
      expect(within(table).getAllByRole('rowheader')).toHaveLength(6) // 2 locations + 4 rooms
      expect(api).toHaveBeenCalledWith(`/calendario?check_in=${TODAY_ISO}&check_out=${DEFAULT_CHECK_OUT}`)
      expect(screen.getByRole('list', { name: 'Colores del calendario' })).toBeInTheDocument()
    })

    it('draws the reservations as bars with folio and guest, and shades the rooms out of service', async () => {
      mockApi(availabilityApi({ free: [R101], calendar: CALENDAR }))
      renderWithProviders(<AvailabilityPage />)

      const bar = await screen.findByRole('link', { name: /Reservación R-0007/ })

      expect(bar).toHaveTextContent('R-0007')
      expect(bar).toHaveTextContent('Lucía Pérez')
      expect(bar).toHaveAccessibleName(/Confirmada/)
      expect(bar.closest('td')).toHaveAttribute('colspan', '3')
      expect(bar).toHaveStyle({ background: 'var(--status-reservation-confirmed-bg)' })
      const shadedRow = screen.getByRole('rowheader', { name: /^202/ }).closest('tr') as HTMLElement
      expect(within(shadedRow).getByText('Fuera de servicio')).toBeInTheDocument()
    })

    it('opens the reservation when a bar is clicked', async () => {
      const user = userEvent.setup()
      mockApi(availabilityApi({ free: [R101], calendar: CALENDAR }))
      renderWithProviders(<AvailabilityPage />)

      await user.click(await screen.findByRole('link', { name: /Reservación R-0007/ }))

      expect(await screen.findByRole('heading', { name: 'Detalle de la reservación' })).toBeInTheDocument()
      expect(screen.getByTestId('destination')).toHaveTextContent('/reservaciones/7')
    })

    it('lets the receptionist select only the free rooms and create the reservation', async () => {
      const user = userEvent.setup()
      mockApi(availabilityApi({ free: [R101, TORRE_201], calendar: CALENDAR }))
      renderWithProviders(<AvailabilityPage />)
      await screen.findByRole('table')

      // 102 is reserved and 202 is out of service: they cannot be selected.
      expect(await screen.findAllByRole('checkbox')).toHaveLength(2)
      expect(screen.queryByRole('checkbox', { name: '102' })).not.toBeInTheDocument()
      expect(screen.queryByRole('checkbox', { name: '202' })).not.toBeInTheDocument()
      await user.click(screen.getByRole('checkbox', { name: '101' }))
      await user.click(screen.getByRole('button', { name: 'Crear reservación' }))

      expect(await screen.findByRole('heading', { name: 'Nueva reservación' })).toBeInTheDocument()
      expect(screen.getByTestId('destination')).toHaveTextContent(
        `/reservaciones/nueva?llegada=${TODAY_ISO}&salida=${DEFAULT_CHECK_OUT}&habitaciones=1&personas=1`,
      )
    })

    it('can switch to the list of free rooms', async () => {
      const user = userEvent.setup()
      mockApi(availabilityApi({ free: [R101], calendar: CALENDAR }))
      renderWithProviders(<AvailabilityPage />)
      await screen.findByRole('table')

      await user.click(screen.getByRole('button', { name: 'Lista' }))

      expect(await screen.findByRole('list', { name: 'Habitaciones libres' })).toBeInTheDocument()
      expect(screen.queryByRole('table')).not.toBeInTheDocument()
    })
  })
})
