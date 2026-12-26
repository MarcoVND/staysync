import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { hotelSessionStore } from '../../shared/auth'
import { ToastProvider } from '../../shared/design-system'
import { RealtimeProvider } from '../../shared/realtime'
import { controllableStream, serverEvent } from '../../shared/realtime/test-streams'
import { apiFailure, mockApi, signInAs } from '../../shared/testing/api-test-helpers'
import type { CleaningProgress, CleaningTask } from './cleaning-api'
import { cleaningTask, NOW } from './cleaning-test-helpers'
import { Component as MyTaskDetailPage } from './MyTaskDetailPage'

async function advance(milliseconds = 0) {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(milliseconds)
  })
}

function renderDetail(stream?: ReturnType<typeof controllableStream>) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const tree = (
    <ToastProvider>
      <MemoryRouter initialEntries={['/mis-tareas/3']}>
        <Routes>
          <Route path="/mis-tareas/:id" element={<MyTaskDetailPage />} />
          <Route path="/mis-tareas" element={<p>Lista de mis tareas</p>} />
        </Routes>
      </MemoryRouter>
    </ToastProvider>
  )
  render(
    <QueryClientProvider client={queryClient}>
      {stream ? (
        <RealtimeProvider openStream={() => Promise.resolve(stream.response)}>
          {tree}
        </RealtimeProvider>
      ) : (
        tree
      )}
    </QueryClientProvider>,
  )
}

const ASSIGNED = cleaningTask({
  id: 3,
  status: 'assigned',
  room: { id: 30, code: '101', location_id: 10, location_name: 'Centro' },
  assignee: { id: 1, full_name: 'Ana López' },
  assigned_by: { id: 9, full_name: 'Rosa Recepción' },
  assigned_at: '2026-03-10T17:00:00Z', // 11:00 in Mexico City
})
const IN_PROGRESS: CleaningTask = {
  ...ASSIGNED,
  status: 'in_progress',
  started_at: '2026-03-10T17:30:00Z', // 11:30
}

describe('MyTaskDetailPage', () => {
  beforeEach(() => {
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

  it('shows the room, the location, the kind, the status, who assigned it and the hour', async () => {
    mockApi(() => ASSIGNED)
    renderDetail()
    await advance()

    expect(screen.getByRole('heading', { name: 'Habitación 101' })).toBeInTheDocument()
    expect(screen.getByText('Centro', { selector: 'dd' })).toBeInTheDocument()
    expect(screen.getByText('Limpieza de salida', { selector: 'dd' })).toBeInTheDocument()
    expect(screen.getByText('Asignada', { selector: 'span' })).toBeInTheDocument()
    expect(screen.getByText('Rosa Recepción')).toBeInTheDocument()
    expect(screen.getByText('11:00')).toBeInTheDocument()
    expect(screen.queryByText('Hora de inicio')).not.toBeInTheDocument()
    expect(screen.queryByText('Hora de fin')).not.toBeInTheDocument()
  })

  it('shows «Iniciar limpieza» when the task is assigned and starts it', async () => {
    let task: CleaningTask = ASSIGNED
    const api = mockApi((_path, init) => {
      if (init?.method === 'POST') {
        task = IN_PROGRESS
        return { ...IN_PROGRESS, room_status: 'cleaning' } satisfies CleaningProgress
      }
      return task
    })
    renderDetail()
    await advance()
    expect(screen.queryByRole('button', { name: /Terminar/ })).not.toBeInTheDocument()

    await act(async () => {
      screen.getByRole('button', { name: 'Iniciar limpieza de la habitación 101' }).click()
    })
    await advance()

    expect(api).toHaveBeenCalledWith('/limpieza/tareas/3/iniciar', { method: 'POST' })
    expect(screen.getByText('11:30')).toBeInTheDocument()
    expect(screen.getByText('Hora de inicio')).toBeInTheDocument()
    expect(
      screen.getByRole('button', { name: 'Terminar limpieza de la habitación 101' }),
    ).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Iniciar limpieza/ })).not.toBeInTheDocument()
  })

  it('shows «Terminar» when the task is being cleaned and confirms the room is ready', async () => {
    let task: CleaningTask = IN_PROGRESS
    const api = mockApi((_path, init) => {
      if (init?.method === 'POST') {
        task = { ...IN_PROGRESS, status: 'done', finished_at: '2026-03-10T18:00:00Z' }
        return { ...task, room_status: 'available' } satisfies CleaningProgress
      }
      return task
    })
    renderDetail()
    await advance()

    await act(async () => {
      screen.getByRole('button', { name: 'Terminar limpieza de la habitación 101' }).click()
    })
    await advance()

    expect(api).toHaveBeenCalledWith('/limpieza/tareas/3/terminar', { method: 'POST' })
    expect(screen.getByRole('status')).toHaveTextContent('Habitación 101 lista')
    expect(screen.getByText('Hora de fin')).toBeInTheDocument()
    expect(screen.getByText('12:00', { selector: 'dd' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Terminar|Iniciar/ })).not.toBeInTheDocument()
  })

  it('says the room stayed out of service when an open report blocks it', async () => {
    let task: CleaningTask = IN_PROGRESS
    mockApi((_path, init) => {
      if (init?.method === 'POST') {
        task = { ...IN_PROGRESS, status: 'done', finished_at: '2026-03-10T18:00:00Z' }
        return { ...task, room_status: 'out_of_service' } satisfies CleaningProgress
      }
      return task
    })
    renderDetail()
    await advance()

    await act(async () => {
      screen.getByRole('button', { name: 'Terminar limpieza de la habitación 101' }).click()
    })
    await advance()

    expect(screen.getByRole('status')).toHaveTextContent(
      'Habitación 101 quedó Fuera de servicio por un reporte abierto',
    )
  })

  it('says the API message on a 409 and refreshes the task', async () => {
    let task: CleaningTask = ASSIGNED
    const api = mockApi((_path, init) => {
      if (init?.method === 'POST') {
        task = IN_PROGRESS
        throw apiFailure(
          409,
          'cleaning_task_invalid_transition',
          'La limpieza de esta habitación ya está iniciada.',
        )
      }
      return task
    })
    renderDetail()
    await advance()

    await act(async () => {
      screen.getByRole('button', { name: 'Iniciar limpieza de la habitación 101' }).click()
    })
    await advance()

    expect(screen.getByText('La limpieza de esta habitación ya está iniciada.')).toBeInTheDocument()
    expect(api.mock.calls.filter(([path]) => path === '/limpieza/mis-tareas/3')).toHaveLength(2)
    expect(
      screen.getByRole('button', { name: 'Terminar limpieza de la habitación 101' }),
    ).toBeInTheDocument()
  })

  it('asks to try again when starting fails for another reason', async () => {
    mockApi((_path, init) => {
      if (init?.method === 'POST') throw apiFailure(500, 'server_error', 'Error interno')
      return ASSIGNED
    })
    renderDetail()
    await advance()

    await act(async () => {
      screen.getByRole('button', { name: 'Iniciar limpieza de la habitación 101' }).click()
    })
    await advance()

    expect(screen.getByText('No se pudo iniciar la limpieza')).toBeInTheDocument()
    expect(screen.getByText('Inténtalo de nuevo en unos momentos.')).toBeInTheDocument()
  })

  it('links to «Reportar falla» with the room of the task', async () => {
    mockApi(() => ASSIGNED)
    renderDetail()
    await advance()

    expect(screen.getByRole('link', { name: 'Reportar falla' })).toHaveAttribute(
      'href',
      '/reportar-falla?habitacion=30',
    )
  })

  it('has no actions on a task that is over', async () => {
    mockApi(() => ({ ...IN_PROGRESS, status: 'done', finished_at: '2026-03-10T17:50:00Z' }))
    renderDetail()
    await advance()

    expect(screen.queryByRole('button')).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /Reportar falla/ })).not.toBeInTheDocument()
  })

  it('says the task is not found (404: it does not exist or is not mine) and goes back to the list', async () => {
    mockApi(() => {
      throw apiFailure(404, 'not_found', 'No se encontró el recurso.')
    })
    renderDetail()
    await advance()

    expect(screen.getByText('No encontramos esta tarea')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Iniciar|Terminar/ })).not.toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Ir a Mis tareas' })).toHaveAttribute(
      'href',
      '/mis-tareas',
    )
  })

  it('shows the loading state and then the error with «Reintentar»', async () => {
    let fail = true
    mockApi(() => {
      if (fail) throw apiFailure(500, 'server_error', 'Error interno')
      return ASSIGNED
    })
    renderDetail()
    expect(screen.getByRole('status')).toHaveAttribute('aria-busy', 'true')
    await advance(5000) // the query retries a server error twice before giving up

    expect(screen.getByRole('alert')).toHaveTextContent('No pudimos cargar la tarea')
    fail = false
    await act(async () => {
      screen.getByRole('button', { name: 'Reintentar' }).click()
    })
    await advance()

    expect(screen.getByRole('heading', { name: 'Habitación 101' })).toBeInTheDocument()
  })

  it('refreshes when a cleaning_task.changed event arrives', async () => {
    let task: CleaningTask = ASSIGNED
    mockApi(() => structuredClone(task))
    const stream = controllableStream()
    renderDetail(stream)
    await advance()
    expect(screen.getByRole('button', { name: /Iniciar limpieza/ })).toBeInTheDocument()

    task = IN_PROGRESS
    stream.write(serverEvent('cleaning_task.changed', 3))
    await advance()

    expect(screen.getByRole('button', { name: /Terminar/ })).toBeInTheDocument()
  })
})
