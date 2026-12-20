import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it } from 'vitest'

import { hotelSessionStore } from '../../shared/auth'
import { apiFailure, mockApi, signInAs } from '../../shared/testing/api-test-helpers'
import { boardRoom, LOCATIONS, renderBoard, sampleBoard } from './room-board-test-helpers'
import type { RoomBoardEntry } from './room-board-api'

function boardApi(rooms: RoomBoardEntry[] | ((path: string) => RoomBoardEntry[]) = sampleBoard()) {
  return mockApi((path) => {
    if (path.startsWith('/habitaciones/estado'))
      return typeof rooms === 'function' ? rooms(path) : rooms
    if (path === '/locaciones') return LOCATIONS
    throw new Error(`Unexpected request ${path}`)
  })
}

function boardRequests(api: ReturnType<typeof mockApi>): string[] {
  return api.mock.calls
    .map(([path]) => path)
    .filter((path) => path.startsWith('/habitaciones/estado'))
}

describe('RoomBoardPage', () => {
  beforeEach(() => {
    hotelSessionStore.clear()
    signInAs('receptionist')
  })

  describe('the board', () => {
    it('groups the cards by location with the code, type and status of each room', async () => {
      boardApi()
      renderBoard()

      const centro = within(await screen.findByRole('region', { name: /Centro/ }))
      const norte = within(screen.getByRole('region', { name: /Torre Norte/ }))
      expect(centro.getAllByRole('button').map((card) => card.textContent)).toEqual([
        expect.stringContaining('101'),
        expect.stringContaining('102'),
      ])
      expect(norte.getAllByRole('button')).toHaveLength(3)
      expect(centro.getByRole('button', { name: /Habitación 101/ })).toHaveTextContent('Ocupada')
      expect(centro.getByRole('button', { name: /Habitación 101/ })).toHaveTextContent('Doble')
      expect(centro.getByRole('button', { name: /Habitación 102/ })).toHaveTextContent('Disponible')
      expect(norte.getByRole('button', { name: /Habitación 201/ })).toHaveTextContent('Sucia')
      expect(norte.getByRole('button', { name: /Habitación 202/ })).toHaveTextContent(
        'Fuera de servicio',
      )
      expect(norte.getByRole('button', { name: /Habitación 203/ })).toHaveTextContent('En limpieza')
    })

    it('shows the guest of an occupied room and who is responsible for the cleaning', async () => {
      boardApi()
      renderBoard()

      const occupied = await screen.findByRole('button', {
        name: /Habitación 101/,
      })
      const dirty = screen.getByRole('button', { name: /Habitación 201/ })
      expect(occupied).toHaveTextContent('Ana Pérez')
      expect(dirty).toHaveTextContent('Limpia Mari Limpia')
      // Rooms without them say nothing about it.
      expect(screen.getByRole('button', { name: /Habitación 102/ })).not.toHaveTextContent('Limpi')
      expect(screen.getByRole('button', { name: /Habitación 102/ })).not.toHaveTextContent('Beto')
    })

    it('says when a cleaning task is still not assigned', async () => {
      boardApi([
        boardRoom({
          status: 'dirty',
          cleaning_task: { id: 1, status: 'pending', assignee: null },
        }),
      ])
      renderBoard()

      expect(await screen.findByRole('button', { name: /Habitación 101/ })).toHaveTextContent(
        'Limpieza sin asignar',
      )
    })

    it('describes each card to a screen reader with its status in words', async () => {
      boardApi()
      renderBoard()

      expect(
        await screen.findByRole('button', {
          name: 'Habitación 201. Doble. Sucia. Limpieza: Mari Limpia',
        }),
      ).toBeInTheDocument()
      expect(
        screen.getByRole('button', {
          name: 'Habitación 101. Doble. Ocupada. Huésped: Ana Pérez',
        }),
      ).toBeInTheDocument()
    })

    it('has a legend with the five states, each with its color and its text', async () => {
      boardApi()
      renderBoard()

      const legend = within(await screen.findByRole('list', { name: 'Leyenda de colores' }))
      expect(legend.getAllByRole('listitem').map((item) => item.textContent)).toEqual([
        'Disponible',
        'Ocupada',
        'Sucia',
        'En limpieza',
        'Fuera de servicio',
      ])
    })

    it('shows the loading state, then the error with a retry, then the data', async () => {
      let failing = true
      mockApi((path) => {
        if (path === '/locaciones') return LOCATIONS
        if (failing) throw apiFailure(500, 'internal_error', 'Error')
        return sampleBoard()
      })
      renderBoard()

      expect(screen.getByRole('status')).toHaveAttribute('aria-busy', 'true')
      expect(await screen.findByRole('alert')).toHaveTextContent('No se pudo cargar la información')
      expect(screen.getByRole('alert')).toHaveTextContent(
        'No pudimos cargar el estado de las habitaciones',
      )

      failing = false
      await userEvent.setup().click(screen.getByRole('button', { name: 'Reintentar' }))

      expect(await screen.findByRole('button', { name: /Habitación 101/ })).toBeInTheDocument()
    })

    it('invites to register rooms when the hotel has none', async () => {
      boardApi([])
      renderBoard()

      expect(await screen.findByText('Aún no hay habitaciones registradas')).toBeInTheDocument()
      expect(screen.queryByRole('button', { name: 'Quitar filtros' })).not.toBeInTheDocument()
    })
  })

  describe('the filters', () => {
    it('asks for every room at first and offers every location and state', async () => {
      const api = boardApi()
      renderBoard()

      await screen.findByRole('button', { name: /Habitación 101/ })
      expect(boardRequests(api)).toEqual(['/habitaciones/estado'])
      const location = screen.getByRole('combobox', { name: 'Locación' })
      const status = screen.getByRole('combobox', { name: 'Estado' })
      await waitFor(() => {
        expect(
          within(location)
            .getAllByRole('option')
            .map((option) => option.textContent),
        ).toEqual(['Todas las locaciones', 'Centro', 'Torre Norte'])
      })
      expect(
        within(status)
          .getAllByRole('option')
          .map((option) => option.textContent),
      ).toEqual([
        'Todos los estados',
        'Disponible',
        'Ocupada',
        'Sucia',
        'En limpieza',
        'Fuera de servicio',
      ])
    })

    it('filters by location and keeps it in the URL', async () => {
      const api = boardApi((path) =>
        path.includes('location_id=20')
          ? sampleBoard().filter((room) => room.location.id === 20)
          : sampleBoard(),
      )
      renderBoard()
      await screen.findByRole('button', { name: /Habitación 101/ })
      await waitFor(() => {
        expect(screen.getByRole('option', { name: 'Torre Norte' })).toBeInTheDocument()
      })

      await userEvent
        .setup()
        .selectOptions(screen.getByRole('combobox', { name: 'Locación' }), 'Torre Norte')

      await waitFor(() => {
        expect(screen.queryByRole('button', { name: /Habitación 101/ })).not.toBeInTheDocument()
      })
      expect(screen.getByRole('button', { name: /Habitación 201/ })).toBeInTheDocument()
      expect(boardRequests(api).at(-1)).toBe('/habitaciones/estado?location_id=20')
      expect(screen.getByTestId('url')).toHaveTextContent('/habitaciones?locacion=20')
    })

    it('filters by status', async () => {
      const api = boardApi((path) =>
        path.includes('status=dirty')
          ? sampleBoard().filter((room) => room.status === 'dirty')
          : sampleBoard(),
      )
      renderBoard()
      await screen.findByRole('button', { name: /Habitación 101/ })

      await userEvent
        .setup()
        .selectOptions(screen.getByRole('combobox', { name: 'Estado' }), 'Sucia')

      expect(await screen.findAllByRole('button', { name: /Habitación/ })).toHaveLength(1)
      expect(boardRequests(api).at(-1)).toBe('/habitaciones/estado?status=dirty')
      expect(screen.getByTestId('url')).toHaveTextContent('/habitaciones?estado=dirty')
    })

    it('starts with the status of the URL (the counters of the daily panel link to it)', async () => {
      const api = boardApi((path) =>
        path.includes('status=dirty')
          ? sampleBoard().filter((room) => room.status === 'dirty')
          : sampleBoard(),
      )
      renderBoard('/habitaciones?estado=dirty')

      expect(await screen.findByRole('button', { name: /Habitación 201/ })).toBeInTheDocument()
      expect(boardRequests(api)).toEqual(['/habitaciones/estado?status=dirty'])
      expect(screen.getByRole('combobox', { name: 'Estado' })).toHaveValue('dirty')
    })

    it('starts with the location of the URL too, and ignores values that are not valid', async () => {
      const api = boardApi()
      renderBoard('/habitaciones?locacion=20&estado=dormida')

      await screen.findByRole('button', { name: /Habitación 101/ })
      expect(boardRequests(api)).toEqual(['/habitaciones/estado?location_id=20'])
      expect(screen.getByRole('combobox', { name: 'Estado' })).toHaveValue('')
    })

    it('says no room matches and clears the filters from there', async () => {
      const api = boardApi((path) => (path.includes('status=') ? [] : sampleBoard()))
      renderBoard('/habitaciones?estado=cleaning')

      expect(
        await screen.findByText('Ninguna habitación coincide con los filtros'),
      ).toBeInTheDocument()

      await userEvent.setup().click(screen.getByRole('button', { name: 'Quitar filtros' }))

      expect(await screen.findByRole('button', { name: /Habitación 101/ })).toBeInTheDocument()
      expect(boardRequests(api).at(-1)).toBe('/habitaciones/estado')
      expect(screen.getByTestId('url')).toHaveTextContent(/^\/habitaciones$/)
    })

    it('offers the housekeeping staff only their own location', async () => {
      hotelSessionStore.clear()
      signInAs('housekeeping')
      const session = hotelSessionStore.getSession()
      if (session) {
        hotelSessionStore.setSession({
          ...session,
          user: { ...session.user, location_id: 20 },
        })
      }
      boardApi()
      renderBoard()

      await screen.findByRole('button', { name: /Habitación 101/ })
      await waitFor(() => {
        expect(
          within(screen.getByRole('combobox', { name: 'Locación' }))
            .getAllByRole('option')
            .map((option) => option.textContent),
        ).toEqual(['Torre Norte'])
      })
    })
  })

  describe('the side panel', () => {
    it('opens with the stay, the cleaning and the maintenance of the room', async () => {
      boardApi()
      renderBoard()
      const user = userEvent.setup()

      await user.click(await screen.findByRole('button', { name: /Habitación 101/ }))

      const panel = within(await screen.findByRole('dialog', { name: 'Habitación 101' }))
      expect(panel.getByText('Doble · Centro')).toBeInTheDocument()
      expect(panel.getByRole('heading', { name: 'Reservación actual' })).toBeInTheDocument()
      expect(panel.getByText('R-0007')).toBeInTheDocument()
      expect(panel.getByText('Ana Pérez')).toBeInTheDocument()
      expect(panel.getByText('9 mar 2026 – 12 mar 2026')).toBeInTheDocument()
      expect(panel.getByText('No hay una tarea de limpieza abierta.')).toBeInTheDocument()
      expect(panel.getByText('No hay reportes de mantenimiento abiertos.')).toBeInTheDocument()
    })

    it('shows the next arrival of a room that is not occupied', async () => {
      boardApi()
      renderBoard()

      await userEvent.setup().click(await screen.findByRole('button', { name: /Habitación 102/ }))

      const panel = within(await screen.findByRole('dialog', { name: 'Habitación 102' }))
      expect(panel.getByRole('heading', { name: 'Próxima llegada' })).toBeInTheDocument()
      expect(panel.getByText('R-0008')).toBeInTheDocument()
      expect(panel.getByText('Beto Ruiz')).toBeInTheDocument()
      expect(panel.getByText('15 mar 2026 – 17 mar 2026')).toBeInTheDocument()
    })

    it('says there is no arrival when the room has none', async () => {
      boardApi([boardRoom()])
      renderBoard()

      await userEvent.setup().click(await screen.findByRole('button', { name: /Habitación 101/ }))

      const panel = within(await screen.findByRole('dialog'))
      expect(
        panel.getByText('No hay llegadas confirmadas para esta habitación.'),
      ).toBeInTheDocument()
      expect(panel.queryByRole('link', { name: 'Ver reservación' })).not.toBeInTheDocument()
    })

    it('shows the state and the person of the open cleaning task', async () => {
      boardApi()
      renderBoard()

      await userEvent.setup().click(await screen.findByRole('button', { name: /Habitación 201/ }))

      const panel = within(await screen.findByRole('dialog', { name: 'Habitación 201' }))
      expect(panel.getByRole('heading', { name: 'Limpieza' })).toBeInTheDocument()
      expect(panel.getByText('Asignada')).toBeInTheDocument()
      expect(panel.getByText('Mari Limpia')).toBeInTheDocument()
    })

    it('says a task has nobody responsible yet', async () => {
      boardApi([
        boardRoom({
          status: 'dirty',
          cleaning_task: { id: 1, status: 'pending', assignee: null },
        }),
      ])
      renderBoard()

      await userEvent.setup().click(await screen.findByRole('button', { name: /Habitación 101/ }))

      const panel = within(await screen.findByRole('dialog'))
      expect(panel.getByText('Pendiente')).toBeInTheDocument()
      expect(panel.getByText('Sin asignar')).toBeInTheDocument()
    })

    it('lists the open maintenance reports with their total', async () => {
      boardApi()
      renderBoard()

      await userEvent.setup().click(await screen.findByRole('button', { name: /Habitación 202/ }))

      const panel = within(await screen.findByRole('dialog', { name: 'Habitación 202' }))
      expect(
        panel.getByText(/4 reportes abiertos \(se muestran los 2 más recientes\)/),
      ).toBeInTheDocument()
      const reports = panel.getAllByRole('listitem')
      expect(reports).toHaveLength(2)
      expect(reports[0]).toHaveTextContent('Regadera rota')
      expect(reports[0]).toHaveTextContent('Abierto · Impide usar la habitación')
      expect(reports[1]).toHaveTextContent('Foco fundido')
      expect(reports[1]).toHaveTextContent('En proceso')
    })

    it('has «Ver reservación», which opens the reservation of the stay', async () => {
      boardApi()
      renderBoard()
      const user = userEvent.setup()
      await user.click(await screen.findByRole('button', { name: /Habitación 101/ }))

      await user.click(
        within(await screen.findByRole('dialog')).getByRole('link', {
          name: 'Ver reservación',
        }),
      )

      expect(
        await screen.findByRole('heading', { name: 'Detalle de reservación' }),
      ).toBeInTheDocument()
    })

    it('points «Ver reservación» to the next arrival when the room is not occupied', async () => {
      boardApi()
      renderBoard()

      await userEvent.setup().click(await screen.findByRole('button', { name: /Habitación 102/ }))

      expect(
        within(await screen.findByRole('dialog')).getByRole('link', {
          name: 'Ver reservación',
        }),
      ).toHaveAttribute('href', '/reservaciones/8')
    })

    it('shows no action that does nothing: only «Ver reservación», and not to a role without reservations', async () => {
      hotelSessionStore.clear()
      signInAs('housekeeping')
      boardApi()
      renderBoard()

      await userEvent.setup().click(await screen.findByRole('button', { name: /Habitación 101/ }))

      const panel = within(await screen.findByRole('dialog'))
      expect(panel.queryByRole('link', { name: 'Ver reservación' })).not.toBeInTheDocument()
      expect(
        panel.queryByRole('group', { name: 'Acciones de la habitación' }),
      ).not.toBeInTheDocument()
      expect(panel.queryByRole('button', { name: /Asignar limpieza/ })).not.toBeInTheDocument()
    })

    it('closes with Escape and gives the focus back to the card', async () => {
      boardApi()
      renderBoard()
      const user = userEvent.setup()
      const card = await screen.findByRole('button', {
        name: /Habitación 101/,
      })
      await user.click(card)
      expect(await screen.findByRole('dialog')).toBeInTheDocument()

      await user.keyboard('{Escape}')

      await waitFor(() => {
        expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
      })
      expect(card).toHaveFocus()
    })

    it('moves the focus into the panel when it opens and closes with its button', async () => {
      boardApi()
      renderBoard()
      const user = userEvent.setup()
      const card = await screen.findByRole('button', {
        name: /Habitación 101/,
      })

      await user.click(card)

      const dialog = await screen.findByRole('dialog')
      expect(dialog).toContainElement(document.activeElement as HTMLElement)
      await user.click(within(dialog).getByRole('button', { name: 'Cerrar' }))
      await waitFor(() => {
        expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
      })
      expect(card).toHaveFocus()
    })

    it('follows the room while it is open: a new status shows in the panel', async () => {
      let status: RoomBoardEntry['status'] = 'dirty'
      boardApi(() => [boardRoom({ status })])
      const { queryClient } = renderBoard()
      await userEvent.setup().click(await screen.findByRole('button', { name: /Habitación 101/ }))
      const panel = within(await screen.findByRole('dialog'))
      expect(panel.getByText('Sucia')).toBeInTheDocument()

      status = 'available'
      await queryClient.invalidateQueries({ queryKey: ['room-board'] })

      expect(await panel.findByText('Disponible')).toBeInTheDocument()
    })
  })
})
