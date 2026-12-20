import { QueryClient } from '@tanstack/react-query'
import { act, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { hotelSessionStore } from '../../shared/auth'
import { RealtimeProvider } from '../../shared/realtime'
import { controllableStream, serverEvent } from '../../shared/realtime/test-streams'
import { mockApi, signInAs } from '../../shared/testing/api-test-helpers'
import { boardRoom, LOCATIONS, renderBoard } from './room-board-test-helpers'
import type { RoomBoardEntry } from './room-board-api'

async function advance(milliseconds = 0) {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(milliseconds)
  })
}

describe('the room board in real time', () => {
  let rooms: RoomBoardEntry[]

  beforeEach(() => {
    vi.useFakeTimers()
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(true)
    hotelSessionStore.clear()
    signInAs('receptionist')
    rooms = [boardRoom({ status: 'dirty' })]
  })
  afterEach(() => {
    vi.useRealTimers()
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  function renderWithChannel() {
    const api = mockApi((path) => (path === '/locaciones' ? LOCATIONS : structuredClone(rooms)))
    const stream = controllableStream()
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    renderBoard('/habitaciones', queryClient, (tree) => (
      <RealtimeProvider openStream={() => Promise.resolve(stream.response)}>
        {tree}
      </RealtimeProvider>
    ))
    const boardRequests = () =>
      api.mock.calls.filter(([path]) => path.startsWith('/habitaciones/estado')).length
    return { stream, boardRequests }
  }

  it.each(['room.status_changed', 'reservation.changed', 'cleaning_task.changed'])(
    'asks the API again when «%s» arrives, so the cards change at once',
    async (eventType) => {
      const { stream, boardRequests } = renderWithChannel()
      await advance()
      expect(
        screen.getByRole('button', { name: /Habitación 101. Doble. Sucia/ }),
      ).toBeInTheDocument()
      expect(boardRequests()).toBe(1)

      rooms = [
        boardRoom({
          status: 'cleaning',
          cleaning_task: { id: 1, status: 'in_progress', assignee: { id: 3, full_name: 'Mari' } },
        }),
      ]
      stream.write(serverEvent(eventType, 1))
      await advance()

      expect(boardRequests()).toBe(2)
      expect(
        screen.getByRole('button', { name: 'Habitación 101. Doble. En limpieza. Limpieza: Mari' }),
      ).toBeInTheDocument()
    },
  )

  it('does not ask again for an event it does not show (a notification)', async () => {
    const { stream, boardRequests } = renderWithChannel()
    await advance()

    stream.write(serverEvent('notification.created', 1))
    await advance()

    expect(boardRequests()).toBe(1)
  })
})
