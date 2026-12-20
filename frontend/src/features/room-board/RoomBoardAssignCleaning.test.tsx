import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it } from 'vitest'

import { hotelSessionStore } from '../../shared/auth'
import { mockApi, signInAs } from '../../shared/testing/api-test-helpers'
import { cleaningTask } from '../cleaning/cleaning-test-helpers'
import { boardRoom, LOCATIONS, renderBoard } from './room-board-test-helpers'
import type { RoomBoardEntry } from './room-board-api'

const STAFF = [
  { id: 3, full_name: 'Mari Limpia', open_tasks: 1 },
  { id: 4, full_name: 'Lupe Lista', open_tasks: 0 },
]

function dirtyRoom(task: RoomBoardEntry['cleaning_task']): RoomBoardEntry {
  return boardRoom({
    id: 3,
    code: '201',
    status: 'dirty',
    cleaning_task: task,
  })
}

function api(rooms: () => RoomBoardEntry[]) {
  return mockApi((path, init) => {
    if (path.startsWith('/habitaciones/estado')) return rooms()
    if (path === '/locaciones') return LOCATIONS
    if (path === '/limpieza/personal?locacion=10') return STAFF
    if (path === '/limpieza/tareas/5/asignar' && init?.method === 'POST') {
      return cleaningTask({
        id: 5,
        status: 'assigned',
        room: { id: 3, code: '201', location_id: 10, location_name: 'Centro' },
        assignee: { id: 4, full_name: 'Lupe Lista' },
      })
    }
    throw new Error(`Unexpected request ${path}`)
  })
}

async function openPanel() {
  const user = userEvent.setup()
  await user.click(await screen.findByRole('button', { name: /Habitación 201/ }))
  return {
    user,
    panel: within(await screen.findByRole('dialog', { name: 'Habitación 201' })),
  }
}

describe('the «Asignar limpieza» action of the room board', () => {
  beforeEach(() => {
    hotelSessionStore.clear()
    signInAs('receptionist')
  })

  it.each([
    ['pending', null, 'Asignar limpieza'],
    ['assigned', { id: 3, full_name: 'Mari Limpia' }, 'Reasignar limpieza'],
  ] as const)(
    'is offered for a %s task and opens the dialog of /limpieza with the staff of the room location',
    async (status, assignee, dialogTitle) => {
      api(() => [dirtyRoom({ id: 5, status, assignee })])
      renderBoard()
      const { user, panel } = await openPanel()

      await user.click(panel.getByRole('button', { name: 'Asignar limpieza' }))

      const dialog = within(await screen.findByRole('dialog', { name: dialogTitle }))
      expect(dialog.getByText('Habitación 201 · Centro')).toBeInTheDocument()
      expect(await dialog.findByRole('radio', { name: /Lupe Lista/ })).toBeEnabled()
      expect(dialog.getAllByRole('radio')).toHaveLength(2)
    },
  )

  it('assigns from the panel and refreshes the board', async () => {
    const mock = api(() => [dirtyRoom({ id: 5, status: 'pending', assignee: null })])
    renderBoard()
    const { user, panel } = await openPanel()
    await user.click(panel.getByRole('button', { name: 'Asignar limpieza' }))
    const dialog = within(await screen.findByRole('dialog', { name: 'Asignar limpieza' }))

    await user.click(await dialog.findByRole('radio', { name: /Lupe Lista/ }))
    await user.click(dialog.getByRole('button', { name: 'Asignar' }))

    expect(await screen.findByText('Lupe Lista limpiará la habitación 201.')).toBeInTheDocument()
    expect(mock.mock.calls).toContainEqual([
      '/limpieza/tareas/5/asignar',
      { method: 'POST', body: { user_id: 4 } },
    ])
    await waitFor(() => {
      expect(
        mock.mock.calls.filter(([path]) => path.startsWith('/habitaciones/estado')),
      ).toHaveLength(2)
    })
  })

  it.each([
    ['a room without an open task', null],
    [
      'a task already in progress',
      { id: 5, status: 'in_progress', assignee: { id: 3, full_name: 'Mari' } },
    ],
  ] as const)('is not offered for %s', async (_name, task) => {
    api(() => [dirtyRoom(task)])
    renderBoard()
    const { panel } = await openPanel()

    expect(panel.queryByRole('button', { name: 'Asignar limpieza' })).not.toBeInTheDocument()
  })

  it('is not offered to the cleaning staff, who cannot assign', async () => {
    hotelSessionStore.clear()
    signInAs('housekeeping')
    api(() => [dirtyRoom({ id: 5, status: 'pending', assignee: null })])
    renderBoard()
    const { panel } = await openPanel()

    expect(panel.queryByRole('button', { name: 'Asignar limpieza' })).not.toBeInTheDocument()
  })

  it('is offered to the manager too', async () => {
    hotelSessionStore.clear()
    signInAs('manager')
    api(() => [dirtyRoom({ id: 5, status: 'pending', assignee: null })])
    renderBoard()
    const { panel } = await openPanel()

    expect(panel.getByRole('button', { name: 'Asignar limpieza' })).toBeInTheDocument()
  })
})
