import { QueryClient } from '@tanstack/react-query'
import { act, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { hotelSessionStore } from '../../shared/auth'
import { RealtimeProvider } from '../../shared/realtime'
import { controllableStream, serverEvent } from '../../shared/realtime/test-streams'
import { apiFailure, mockApi, signInAs } from '../../shared/testing/api-test-helpers'
import type { CleaningTask } from './cleaning-api'
import {
  cleaningTask,
  LOCATIONS,
  NOW,
  renderCleaning,
  sampleTasks,
  STAFF_CENTRO,
  STAFF_NORTE,
} from './cleaning-test-helpers'

interface ApiState {
  tasks: CleaningTask[]
  assignFailure?: Error
}

function cleaningApi(state: ApiState = { tasks: sampleTasks() }) {
  return mockApi((path, init) => {
    if (path.startsWith('/limpieza/tareas') && init?.method === 'POST') {
      if (state.assignFailure) throw state.assignFailure
      return cleaningTask({
        id: 1,
        status: 'assigned',
        assignee: { id: 7, full_name: 'Lupe Lista' },
      })
    }
    if (path.startsWith('/limpieza/tareas')) {
      const location = new URL(path, 'http://x').searchParams.get('location_id')
      return state.tasks.filter(
        (task) => location === null || task.room.location_id === Number(location),
      )
    }
    if (path === '/limpieza/personal?locacion=10') return STAFF_CENTRO
    if (path === '/limpieza/personal?locacion=20') return STAFF_NORTE
    if (path === '/locaciones') return LOCATIONS
    throw new Error(`Unexpected request ${path}`)
  })
}

function requests(api: ReturnType<typeof mockApi>, prefix: string) {
  return api.mock.calls.filter(([path]) => path.startsWith(prefix))
}

describe('CleaningPage', () => {
  beforeEach(() => {
    // Only the clock: the timers of the promises stay real.
    vi.useFakeTimers({ toFake: ['Date'], now: NOW })
    hotelSessionStore.clear()
    signInAs('receptionist')
  })
  afterEach(() => {
    vi.useRealTimers()
  })

  describe('the columns', () => {
    it('has the four columns with the tasks of each one and their count', async () => {
      cleaningApi()
      renderCleaning()

      const expected: [string, string][] = [
        ['Pendientes', '101'],
        ['Asignadas', '102'],
        ['En limpieza', '201'],
        ['Terminadas hoy', '202'],
      ]
      for (const [name, code] of expected) {
        const column = within(await screen.findByRole('region', { name: new RegExp(name) }))
        expect(column.getAllByRole('article')).toHaveLength(1)
        expect(
          column.getByRole('article', {
            name: new RegExp(`Habitación ${code}`),
          }),
        ).toBeInTheDocument()
      }
      expect(
        screen
          .getAllByRole('region')
          .map((region) => region.getAttribute('aria-labelledby'))
          .filter((id) => id !== null),
      ).toEqual([
        'cleaning-column-pending',
        'cleaning-column-assigned',
        'cleaning-column-in_progress',
        'cleaning-column-done',
      ])
    })

    it('shows on a card the room, the location, how long ago it was created and who has it', async () => {
      cleaningApi()
      renderCleaning()

      const pending = within(await screen.findByRole('article', { name: /Habitación 101/ }))
      expect(pending.getByText('Centro')).toBeInTheDocument()
      expect(pending.getByText('hace 1 h 10 min')).toBeInTheDocument()
      expect(pending.getByText('Sin asignar')).toBeInTheDocument()
      expect(pending.queryByText('Asignada por')).not.toBeInTheDocument()
    })

    it('shows who was assigned, who assigned and the hours in the time zone of the hotel', async () => {
      cleaningApi()
      renderCleaning()

      const assigned = within(await screen.findByRole('article', { name: /Habitación 102/ }))
      expect(assigned.getByText('Mari Limpia')).toBeInTheDocument()
      expect(assigned.getByText('Rosa Recepción')).toBeInTheDocument()
      const done = within(screen.getByRole('article', { name: /Habitación 202/ }))
      // 15:30Z and 16:15Z are 09:30 and 10:15 in Mexico City.
      expect(done.getByText('09:30')).toBeInTheDocument()
      expect(done.getByText('10:15')).toBeInTheDocument()
    })

    it('says the employee took the task when nobody assigned it', async () => {
      cleaningApi()
      renderCleaning()

      const taken = within(await screen.findByRole('article', { name: /Habitación 201/ }))
      expect(taken.getByText('Nora Norte')).toBeInTheDocument()
      expect(taken.getByText('La tomó el empleado')).toBeInTheDocument()
      expect(taken.getByText('10:30')).toBeInTheDocument()
      expect(taken.queryByText('Fin')).not.toBeInTheDocument()
    })

    it('only offers to assign pending tasks and to reassign assigned ones', async () => {
      cleaningApi()
      renderCleaning()
      await screen.findByRole('article', { name: /Habitación 101/ })

      expect(screen.getByRole('button', { name: 'Asignar habitación 101' })).toBeInTheDocument()
      expect(screen.getByRole('button', { name: 'Reasignar habitación 102' })).toBeInTheDocument()
      expect(screen.getAllByRole('button', { name: /signar/ })).toHaveLength(2)
    })

    it('says a column is empty', async () => {
      cleaningApi({ tasks: [cleaningTask()] })
      renderCleaning()

      expect(await screen.findByText('Nadie está limpiando ahora.')).toBeInTheDocument()
      expect(screen.getByText('Aún no se termina ninguna limpieza hoy.')).toBeInTheDocument()
    })

    it('shows the error with a way to retry', async () => {
      let failing = true
      mockApi((path) => {
        if (path === '/locaciones') return LOCATIONS
        if (failing) throw apiFailure(500, 'server_error', 'Falla')
        return sampleTasks()
      })
      renderCleaning()

      expect(await screen.findByRole('alert')).toHaveTextContent(
        'No pudimos cargar las tareas de limpieza',
      )

      failing = false
      await userEvent
        .setup({ advanceTimers: vi.advanceTimersByTime })
        .click(screen.getByRole('button', { name: 'Reintentar' }))

      expect(await screen.findByRole('article', { name: /Habitación 101/ })).toBeInTheDocument()
    })
  })

  describe('the filter by location', () => {
    it('asks for every location at first and keeps the chosen one in the URL', async () => {
      const api = cleaningApi()
      renderCleaning()
      await screen.findByRole('article', { name: /Habitación 101/ })
      await waitFor(() => {
        expect(screen.getByRole('option', { name: 'Torre Norte' })).toBeInTheDocument()
      })
      expect(requests(api, '/limpieza/tareas').map(([path]) => path)).toEqual(['/limpieza/tareas'])

      await userEvent
        .setup({ advanceTimers: vi.advanceTimersByTime })
        .selectOptions(screen.getByRole('combobox', { name: 'Locación' }), 'Torre Norte')

      await waitFor(() => {
        expect(screen.queryByRole('article', { name: /Habitación 101/ })).not.toBeInTheDocument()
      })
      expect(screen.getByRole('article', { name: /Habitación 201/ })).toBeInTheDocument()
      expect(requests(api, '/limpieza/tareas').at(-1)?.[0]).toBe('/limpieza/tareas?location_id=20')
      expect(screen.getByTestId('url')).toHaveTextContent('/limpieza?locacion=20')
    })

    it('starts with the location of the URL', async () => {
      const api = cleaningApi()
      renderCleaning('/limpieza?locacion=20')

      await screen.findByRole('article', { name: /Habitación 201/ })
      expect(requests(api, '/limpieza/tareas').map(([path]) => path)).toEqual([
        '/limpieza/tareas?location_id=20',
      ])
    })
  })

  describe('assigning', () => {
    function openDialogOf(code: string, name: string) {
      return async () => {
        const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime })
        await user.click(await screen.findByRole('button', { name }))
        const dialog = await screen.findByRole('dialog')
        expect(within(dialog).getByText(`Habitación ${code} · Centro`)).toBeInTheDocument()
        return { user, dialog: within(dialog) }
      }
    }

    it('lists only the staff of the location of the room, with their open tasks', async () => {
      const api = cleaningApi()
      renderCleaning()

      const { dialog } = await openDialogOf('101', 'Asignar habitación 101')()

      expect(await dialog.findByRole('radio', { name: /Mari Limpia/ })).toBeInTheDocument()
      expect(
        dialog.getAllByRole('radio').map((radio) => radio.closest('label')?.textContent),
      ).toEqual(['Mari Limpia2 tareas abiertas', 'Lupe ListaSin tareas abiertas'])
      expect(requests(api, '/limpieza/personal').map(([path]) => path)).toEqual([
        '/limpieza/personal?locacion=10',
      ])
      expect(dialog.getByRole('button', { name: 'Asignar' })).toBeDisabled()
    })

    it('assigns the task, tells it and asks the lists again', async () => {
      const api = cleaningApi()
      renderCleaning()
      const { user, dialog } = await openDialogOf('101', 'Asignar habitación 101')()

      await user.click(await dialog.findByRole('radio', { name: /Lupe Lista/ }))
      await user.click(dialog.getByRole('button', { name: 'Asignar' }))

      await waitFor(() => {
        expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
      })
      const post = requests(api, '/limpieza/tareas/1/asignar')
      expect(post).toEqual([
        ['/limpieza/tareas/1/asignar', { method: 'POST', body: { user_id: 7 } }],
      ])
      expect(await screen.findByText('Lupe Lista limpiará la habitación 101.')).toBeInTheDocument()
      await waitFor(() => {
        expect(
          requests(api, '/limpieza/tareas').filter(([, init]) => init?.method !== 'POST'),
        ).toHaveLength(2)
      })
    })

    it('reassigns: the current employee cannot be chosen again', async () => {
      cleaningApi()
      renderCleaning()
      const { dialog } = await openDialogOf('102', 'Reasignar habitación 102')()

      expect(await screen.findByRole('dialog', { name: 'Reasignar limpieza' })).toBeInTheDocument()
      expect(await dialog.findByRole('radio', { name: /Mari Limpia/ })).toBeDisabled()
      expect(dialog.getByText('Ya tiene esta tarea')).toBeInTheDocument()
      expect(dialog.getByRole('radio', { name: /Lupe Lista/ })).toBeEnabled()
      expect(dialog.getByRole('button', { name: 'Reasignar' })).toBeInTheDocument()
    })

    it('shows the reason of a 422 inside the dialog and keeps it open', async () => {
      cleaningApi({
        tasks: sampleTasks(),
        assignFailure: apiFailure(422, 'validation_error', 'Hay errores en el formulario.', {
          user_id: ['El empleado está inactivo y no puede recibir tareas.'],
        }),
      })
      renderCleaning()
      const { user, dialog } = await openDialogOf('101', 'Asignar habitación 101')()

      await user.click(await dialog.findByRole('radio', { name: /Lupe Lista/ }))
      await user.click(dialog.getByRole('button', { name: 'Asignar' }))

      expect(await dialog.findByRole('alert')).toHaveTextContent(
        'El empleado está inactivo y no puede recibir tareas.',
      )
      expect(screen.getByRole('dialog')).toBeInTheDocument()
    })

    it('shows the message of a 409 (the task already started) and refreshes the lists', async () => {
      const state: ApiState = {
        tasks: sampleTasks(),
        assignFailure: apiFailure(
          409,
          'cleaning_task_not_assignable',
          'La habitación ya se está limpiando, no se puede reasignar la tarea.',
        ),
      }
      const api = cleaningApi(state)
      renderCleaning()
      const { user, dialog } = await openDialogOf('101', 'Asignar habitación 101')()

      await user.click(await dialog.findByRole('radio', { name: /Lupe Lista/ }))
      await user.click(dialog.getByRole('button', { name: 'Asignar' }))

      expect(await dialog.findByRole('alert')).toHaveTextContent('ya se está limpiando')
      await waitFor(() => {
        expect(
          requests(api, '/limpieza/tareas').filter(([, init]) => init?.method !== 'POST'),
        ).toHaveLength(2)
      })
    })

    it('says so when the location has no staff', async () => {
      mockApi((path) => {
        if (path.startsWith('/limpieza/tareas')) return [cleaningTask()]
        if (path.startsWith('/limpieza/personal')) return []
        return LOCATIONS
      })
      renderCleaning()

      const { dialog } = await openDialogOf('101', 'Asignar habitación 101')()

      expect(
        await dialog.findByText(/No hay personal de limpieza activo en esta locación/),
      ).toBeInTheDocument()
      expect(dialog.getByRole('button', { name: 'Asignar' })).toBeDisabled()
    })

    it('can be cancelled without asking the API to assign', async () => {
      const api = cleaningApi()
      renderCleaning()
      const { user, dialog } = await openDialogOf('101', 'Asignar habitación 101')()

      await user.click(dialog.getByRole('button', { name: 'Cancelar' }))

      await waitFor(() => {
        expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
      })
      expect(requests(api, '/limpieza/tareas/1/asignar')).toEqual([])
    })
  })
})

describe('CleaningPage in real time', () => {
  async function advance(milliseconds = 0) {
    await act(async () => {
      await vi.advanceTimersByTimeAsync(milliseconds)
    })
  }

  beforeEach(() => {
    vi.useFakeTimers()
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(true)
    hotelSessionStore.clear()
    signInAs('receptionist')
  })
  afterEach(() => {
    vi.useRealTimers()
    vi.restoreAllMocks()
  })

  it('asks the API again when «cleaning_task.changed» arrives, and moves the card of column', async () => {
    let tasks = [cleaningTask()]
    const api = mockApi((path) => (path === '/locaciones' ? LOCATIONS : structuredClone(tasks)))
    const stream = controllableStream()
    renderCleaning(
      '/limpieza',
      new QueryClient({ defaultOptions: { queries: { retry: false } } }),
      (tree) => (
        <RealtimeProvider openStream={() => Promise.resolve(stream.response)}>
          {tree}
        </RealtimeProvider>
      ),
    )
    await advance()
    const pendingColumn = () => within(screen.getByRole('region', { name: /Pendientes/ }))
    expect(pendingColumn().getByRole('article', { name: /Habitación 101/ })).toBeInTheDocument()
    const taskRequests = () =>
      api.mock.calls.filter(([path]) => path.startsWith('/limpieza/tareas')).length
    expect(taskRequests()).toBe(1)

    tasks = [
      cleaningTask({
        status: 'assigned',
        assignee: { id: 5, full_name: 'Mari Limpia' },
        assigned_by: { id: 1, full_name: 'Rosa Recepción' },
      }),
    ]
    stream.write(serverEvent('cleaning_task.changed', 1))
    await advance()

    expect(taskRequests()).toBe(2)
    expect(pendingColumn().queryByRole('article')).not.toBeInTheDocument()
    expect(
      within(screen.getByRole('region', { name: /Asignadas/ })).getByRole('article', {
        name: /Habitación 101/,
      }),
    ).toBeInTheDocument()
  })
})
