import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { hotelSessionStore } from '../../shared/auth'
import { ToastProvider } from '../../shared/design-system'
import { RealtimeProvider } from '../../shared/realtime'
import { controllableStream, serverEvent } from '../../shared/realtime/test-streams'
import { apiFailure, mockApi, signInAs } from '../../shared/testing/api-test-helpers'
import type { CleaningTask } from './cleaning-api'
import { cleaningTask, NOW } from './cleaning-test-helpers'
import { Component as MyTasksPage } from './MyTasksPage'
import { Component as PendingTasksPage } from './PendingTasksPage'
import { TASK_ACTIONS } from './housekeeping-actions'

async function advance(milliseconds = 0) {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(milliseconds)
  })
}

function renderPage(page: 'pending' | 'mine', stream?: ReturnType<typeof controllableStream>) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const Page = page === 'pending' ? PendingTasksPage : MyTasksPage
  const screenTree = (
    <ToastProvider>
      <MemoryRouter>
        <Page />
      </MemoryRouter>
    </ToastProvider>
  )
  render(
    <QueryClientProvider client={queryClient}>
      {stream ? (
        <RealtimeProvider openStream={() => Promise.resolve(stream.response)}>
          {screenTree}
        </RealtimeProvider>
      ) : (
        screenTree
      )}
    </QueryClientProvider>,
  )
}

const OLDER = cleaningTask({
  id: 1,
  room: { id: 1, code: '101', location_id: 10, location_name: 'Centro' },
  created_at: '2026-03-10T16:50:00Z', // 70 min before NOW
})
const NEWER = cleaningTask({
  id: 2,
  room: { id: 2, code: '102', location_id: 10, location_name: 'Centro' },
  created_at: '2026-03-10T17:35:00Z', // 25 min before NOW
})

describe('housekeeping screens', () => {
  beforeEach(() => {
    // The clock and the timers are fake so the realtime channel and the «hace X min» are deterministic.
    vi.useFakeTimers({ now: NOW })
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(true)
    hotelSessionStore.clear()
    signInAs('housekeeping')
  })
  afterEach(() => {
    vi.useRealTimers()
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  describe('Pendientes', () => {
    it('shows a big card per pending task with the room, the kind, how long it waits and «Tomar»', async () => {
      mockApi(() => [OLDER, NEWER])
      renderPage('pending')
      await advance()

      const [firstCard, secondCard] = screen.getAllByRole('article') as [HTMLElement, HTMLElement]
      const first = within(firstCard)
      expect(first.getByText('101')).toBeInTheDocument()
      expect(first.getByText('Limpieza de salida')).toBeInTheDocument()
      expect(first.getByText('Pendiente hace 1 h 10 min')).toBeInTheDocument()
      expect(first.getByRole('button', { name: 'Tomar habitación 101' })).toBeEnabled()
      expect(within(secondCard).getByText('Pendiente hace 25 min')).toBeInTheDocument()
    })

    it('takes the room: asks the API, says so and asks the list again', async () => {
      let pending: CleaningTask[] = [OLDER, NEWER]
      const api = mockApi((_path, init) => {
        if (init?.method === 'POST') {
          pending = [NEWER]
          return { ...OLDER, status: 'assigned' }
        }
        return pending
      })
      renderPage('pending')
      await advance()

      await act(async () => {
        screen.getByRole('button', { name: 'Tomar habitación 101' }).click()
      })
      await advance()

      expect(api).toHaveBeenCalledWith('/limpieza/tareas/1/tomar', { method: 'POST' })
      expect(screen.getByText('La habitación 101 es tuya. La encuentras en «Mis tareas».')).toBeInTheDocument()
      expect(screen.getAllByRole('article')).toHaveLength(1)
      expect(screen.queryByRole('button', { name: 'Tomar habitación 101' })).not.toBeInTheDocument()
    })

    it('says clearly that somebody was faster (409 task_taken) and the card disappears', async () => {
      let pending: CleaningTask[] = [OLDER, NEWER]
      mockApi((_path, init) => {
        if (init?.method === 'POST') {
          pending = [NEWER]
          throw apiFailure(409, 'task_taken', 'Otra persona ya tomó esta habitación. Elige otra de la lista.')
        }
        return pending
      })
      renderPage('pending')
      await advance()

      await act(async () => {
        screen.getByRole('button', { name: 'Tomar habitación 101' }).click()
      })
      await advance()

      expect(screen.getByText('Ya no está disponible')).toBeInTheDocument()
      expect(
        screen.getByText('Otra persona ya tomó esta habitación. Elige otra de la lista.'),
      ).toBeInTheDocument()
      expect(screen.queryByRole('button', { name: 'Tomar habitación 101' })).not.toBeInTheDocument()
      expect(screen.getByRole('button', { name: 'Tomar habitación 102' })).toBeInTheDocument()
    })

    it('asks to try again when taking fails for another reason', async () => {
      mockApi((_path, init) => {
        if (init?.method === 'POST') throw apiFailure(500, 'server_error', 'Error interno')
        return [OLDER]
      })
      renderPage('pending')
      await advance()

      await act(async () => {
        screen.getByRole('button', { name: 'Tomar habitación 101' }).click()
      })
      await advance()

      expect(screen.getByText('No se pudo tomar la habitación')).toBeInTheDocument()
      expect(screen.getByRole('button', { name: 'Tomar habitación 101' })).toBeInTheDocument()
    })

    it('says there is nothing pending with a kind message', async () => {
      mockApi(() => [])
      renderPage('pending')
      await advance()

      expect(screen.getByText('No hay habitaciones pendientes en tu locación')).toBeInTheDocument()
      expect(screen.queryByRole('article')).not.toBeInTheDocument()
    })

    it('shows the loading state and then the error with «Reintentar»', async () => {
      let fail = true
      mockApi(() => {
        if (fail) throw apiFailure(500, 'server_error', 'Error interno')
        return [OLDER]
      })
      renderPage('pending')
      expect(screen.getByRole('status')).toHaveAttribute('aria-busy', 'true')
      await advance()

      expect(screen.getByRole('alert')).toHaveTextContent('No pudimos cargar las habitaciones pendientes')
      fail = false
      await act(async () => {
        screen.getByRole('button', { name: 'Reintentar' }).click()
      })
      await advance()

      expect(screen.getAllByRole('article')).toHaveLength(1)
    })

    it('refreshes when a cleaning_task.changed event arrives', async () => {
      let pending: CleaningTask[] = [OLDER]
      const api = mockApi(() => structuredClone(pending))
      const stream = controllableStream()
      renderPage('pending', stream)
      await advance()
      expect(screen.getAllByRole('article')).toHaveLength(1)

      pending = [OLDER, NEWER]
      stream.write(serverEvent('cleaning_task.changed', 2))
      await advance()

      expect(api.mock.calls).toHaveLength(2)
      expect(screen.getAllByRole('article')).toHaveLength(2)
    })
  })

  describe('Mis tareas', () => {
    const TOOK_IT = cleaningTask({
      id: 3,
      status: 'assigned',
      room: { id: 3, code: '103', location_id: 10, location_name: 'Centro' },
      assignee: { id: 1, full_name: 'Ana López' },
      assigned_by: null,
      assigned_at: '2026-03-10T17:00:00Z', // 11:00 in Mexico City
    })
    const GIVEN = cleaningTask({
      id: 4,
      status: 'in_progress',
      room: { id: 4, code: '104', location_id: 10, location_name: 'Centro' },
      assignee: { id: 1, full_name: 'Ana López' },
      assigned_by: { id: 9, full_name: 'Rosa Recepción' },
      assigned_at: '2026-03-10T16:00:00Z', // 10:00
      started_at: '2026-03-10T16:30:00Z',
    })
    const FINISHED = cleaningTask({
      id: 5,
      status: 'done',
      room: { id: 5, code: '105', location_id: 10, location_name: 'Centro' },
      assignee: { id: 1, full_name: 'Ana López' },
      assigned_by: { id: 9, full_name: 'Rosa Recepción' },
      assigned_at: '2026-03-10T14:00:00Z',
      started_at: '2026-03-10T14:30:00Z',
      finished_at: '2026-03-10T15:15:00Z', // 09:15
    })

    it('shows my tasks with the room, the kind, the status, who gave it and the hour', async () => {
      mockApi(() => [TOOK_IT, GIVEN, FINISHED])
      renderPage('mine')
      await advance()

      const [took, given, finished] = (
        screen.getAllByRole('article') as [HTMLElement, HTMLElement, HTMLElement]
      ).map((card) => within(card)) as [
        ReturnType<typeof within>,
        ReturnType<typeof within>,
        ReturnType<typeof within>,
      ]
      expect(took.getByText('103')).toBeInTheDocument()
      expect(took.getByText('Limpieza de salida')).toBeInTheDocument()
      expect(took.getByText('Asignada')).toBeInTheDocument()
      expect(took.getByText('La tomaste tú')).toBeInTheDocument()
      expect(took.getByText('11:00')).toBeInTheDocument()
      expect(given.getByText('En limpieza')).toBeInTheDocument()
      expect(given.getByText('Rosa Recepción')).toBeInTheDocument()
      expect(given.getByText('10:00')).toBeInTheDocument()
      expect(finished.getByText('Terminada')).toBeInTheDocument()
      expect(finished.getByText('09:15')).toBeInTheDocument()
    })

    it('links each card to the detail of its task', async () => {
      mockApi(() => [TOOK_IT, GIVEN])
      renderPage('mine')
      await advance()

      expect(screen.getByRole('link', { name: 'Ver detalle de la habitación 103' })).toHaveAttribute(
        'href',
        '/mis-tareas/3',
      )
      expect(screen.getByRole('link', { name: 'Ver detalle de la habitación 104' })).toHaveAttribute(
        'href',
        '/mis-tareas/4',
      )
    })

    it('shows «Iniciar limpieza» on an assigned card, «Terminar» on one in progress and nothing on a finished one', async () => {
      mockApi(() => [TOOK_IT, GIVEN, FINISHED])
      renderPage('mine')
      await advance()

      expect(TASK_ACTIONS.map((action) => action.id)).toEqual(['start-cleaning', 'finish-cleaning'])
      const [took, given, finished] = screen.getAllByRole('article')
      expect(
        within(took!).getByRole('button', { name: 'Iniciar limpieza de la habitación 103' }),
      ).toHaveTextContent('Iniciar limpieza')
      expect(within(took!).queryByRole('button', { name: /Terminar/ })).not.toBeInTheDocument()
      expect(
        within(given!).getByRole('button', { name: 'Terminar limpieza de la habitación 104' }),
      ).toHaveTextContent('Terminar')
      expect(within(finished!).queryByRole('button')).not.toBeInTheDocument()
    })

    it('starts the cleaning from the card and asks the lists again', async () => {
      let mine: CleaningTask[] = [TOOK_IT]
      const api = mockApi((_path, init) => {
        if (init?.method === 'POST') {
          mine = [{ ...TOOK_IT, status: 'in_progress', started_at: '2026-03-10T18:00:00Z' }]
          return { ...mine[0], room_status: 'cleaning' }
        }
        return mine
      })
      renderPage('mine')
      await advance()

      await act(async () => {
        screen.getByRole('button', { name: 'Iniciar limpieza de la habitación 103' }).click()
      })
      await advance()

      expect(api).toHaveBeenCalledWith('/limpieza/tareas/3/iniciar', { method: 'POST' })
      expect(
        screen.getByRole('button', { name: 'Terminar limpieza de la habitación 103' }),
      ).toBeInTheDocument()
      expect(screen.getByText('En limpieza', { selector: 'span' })).toBeInTheDocument()
    })

    it('finishes from the card and confirms that the room is ready', async () => {
      let mine: CleaningTask[] = [GIVEN]
      const api = mockApi((_path, init) => {
        if (init?.method === 'POST') {
          mine = [{ ...GIVEN, status: 'done', finished_at: '2026-03-10T18:00:00Z' }]
          return { ...mine[0], room_status: 'available' }
        }
        return mine
      })
      renderPage('mine')
      await advance()

      await act(async () => {
        screen.getByRole('button', { name: 'Terminar limpieza de la habitación 104' }).click()
      })
      await advance()

      expect(api).toHaveBeenCalledWith('/limpieza/tareas/4/terminar', { method: 'POST' })
      expect(screen.getByText('Habitación 104 lista')).toBeInTheDocument()
      expect(screen.queryByRole('button', { name: /Terminar/ })).not.toBeInTheDocument()
    })

    it('says the API message on a 409 and refreshes the list', async () => {
      let mine: CleaningTask[] = [TOOK_IT]
      mockApi((_path, init) => {
        if (init?.method === 'POST') {
          mine = [{ ...TOOK_IT, status: 'in_progress' }]
          throw apiFailure(
            409,
            'cleaning_task_invalid_transition',
            'La limpieza de esta habitación ya está iniciada.',
          )
        }
        return mine
      })
      renderPage('mine')
      await advance()

      await act(async () => {
        screen.getByRole('button', { name: 'Iniciar limpieza de la habitación 103' }).click()
      })
      await advance()

      expect(screen.getByText('No se pudo iniciar la limpieza')).toBeInTheDocument()
      expect(
        screen.getByText('La limpieza de esta habitación ya está iniciada.'),
      ).toBeInTheDocument()
      expect(
        screen.queryByRole('button', { name: /Iniciar limpieza/ }),
      ).not.toBeInTheDocument()
    })

    it('says there are no tasks with a kind message', async () => {
      mockApi(() => [])
      renderPage('mine')
      await advance()

      expect(screen.getByText('No tienes tareas por ahora')).toBeInTheDocument()
    })

    it('shows the error with «Reintentar»', async () => {
      mockApi(() => {
        throw apiFailure(500, 'server_error', 'Error interno')
      })
      renderPage('mine')
      await advance()

      expect(screen.getByRole('alert')).toHaveTextContent('No pudimos cargar tus tareas')
      expect(screen.getByRole('button', { name: 'Reintentar' })).toBeInTheDocument()
    })

    it('refreshes when a cleaning_task.changed event arrives', async () => {
      let mine: CleaningTask[] = []
      mockApi(() => structuredClone(mine))
      const stream = controllableStream()
      renderPage('mine', stream)
      await advance()
      expect(screen.getByText('No tienes tareas por ahora')).toBeInTheDocument()

      mine = [TOOK_IT]
      stream.write(serverEvent('cleaning_task.changed', 3))
      await advance()

      expect(screen.getAllByRole('article')).toHaveLength(1)
    })
  })
})
