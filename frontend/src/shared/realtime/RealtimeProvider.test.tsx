import { QueryClient, QueryClientProvider, useQuery } from '@tanstack/react-query'
import { act, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { RealtimeProvider } from './RealtimeProvider'
import {
  FALLBACK_POLLING_INTERVAL_MS,
  useFallbackPolling,
  useRealtimeEvent,
  useRealtimeStatus,
} from './realtime-context'
import type { RealtimeEvent } from './events'
import { controllableStream, serverEvent } from './test-streams'

function Probe() {
  const status = useRealtimeStatus()
  const polling = useFallbackPolling()
  return (
    <p>
      {status} / {polling === false ? 'sin polling' : `cada ${String(polling)} ms`}
    </p>
  )
}

function setOnline(online: boolean) {
  vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(online)
  window.dispatchEvent(new Event(online ? 'online' : 'offline'))
}

/** Lets the timers and promises run, and React render what they changed. */
async function advance(milliseconds = 0) {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(milliseconds)
  })
}
const flush = () => advance(0)

describe('RealtimeProvider', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(true)
  })
  afterEach(() => {
    vi.useRealTimers()
    vi.restoreAllMocks()
  })

  function renderProvider(
    openStream: (signal: AbortSignal) => Promise<Response>,
    children: React.ReactNode = <Probe />,
  ) {
    const queryClient = new QueryClient()
    const invalidate = vi.spyOn(queryClient, 'invalidateQueries')
    render(
      <QueryClientProvider client={queryClient}>
        <RealtimeProvider openStream={openStream}>{children}</RealtimeProvider>
      </QueryClientProvider>,
    )
    const invalidatedKeys = () => invalidate.mock.calls.map(([filters]) => filters?.queryKey)
    return { queryClient, invalidate, invalidatedKeys }
  }

  it.each([
    ['reservation.changed', [['reservations'], ['daily-panel'], ['availability'], ['room-board']]],
    ['room.status_changed', [['rooms'], ['daily-panel'], ['room-board'], ['availability'], ['maintenance']]],
    ['maintenance_report.changed', [['maintenance'], ['room-board']]],
    ['cleaning_task.changed', [['cleaning'], ['daily-panel'], ['room-board']]],
    ['notification.created', [['notifications']]],
  ])('%s invalidates the queries it changes', async (type, expectedKeys) => {
    const stream = controllableStream()
    const { invalidatedKeys } = renderProvider(() => Promise.resolve(stream.response))
    await flush()

    stream.write(serverEvent(type, 3))
    await flush()

    expect(invalidatedKeys()).toEqual(expectedKeys)
  })

  it('refetches the screen that is on display when its event arrives', async () => {
    const stream = controllableStream()
    const fetchPanel = vi.fn(() => Promise.resolve('panel'))
    function Panel() {
      useQuery({ queryKey: ['daily-panel', null], queryFn: fetchPanel })
      return null
    }
    renderProvider(() => Promise.resolve(stream.response), <Panel />)
    await flush()
    expect(fetchPanel).toHaveBeenCalledTimes(1)

    stream.write(serverEvent('room.status_changed', 9))
    await flush()

    expect(fetchPanel).toHaveBeenCalledTimes(2)
  })

  it('lets a component listen to an event (extension point of the notifications)', async () => {
    const stream = controllableStream()
    const received: RealtimeEvent[] = []
    function Bell() {
      useRealtimeEvent('notification.created', (event) => received.push(event))
      return null
    }
    renderProvider(() => Promise.resolve(stream.response), <Bell />)
    await flush()

    stream.write(serverEvent('notification.created', 12))
    stream.write(serverEvent('reservation.changed', 1))
    await flush()

    expect(received).toMatchObject([{ type: 'notification.created', entity_id: 12 }])
  })

  it('does not poll while the channel is connected and polls every 30 s while it is down', async () => {
    const stream = controllableStream()
    const second = controllableStream()
    const responses = [stream.response, second.response]
    renderProvider(() => Promise.resolve(responses.shift() as Response))
    expect(screen.getByText('reconnecting / cada 30000 ms')).toBeInTheDocument() // not connected yet
    await flush()
    expect(screen.getByText('connected / sin polling')).toBeInTheDocument()

    stream.end()
    await flush()
    expect(
      screen.getByText(`reconnecting / cada ${String(FALLBACK_POLLING_INTERVAL_MS)} ms`),
    ).toBeInTheDocument()

    await advance(1_000)
    expect(screen.getByText('connected / sin polling')).toBeInTheDocument()
  })

  it('retries with a growing wait while the channel is down', async () => {
    const openStream = vi.fn(() => Promise.reject(new Error('sin red')))
    vi.spyOn(Math, 'random').mockReturnValue(1)
    renderProvider(openStream)

    await flush()
    await advance(1_000)
    await advance(2_000)
    await advance(4_000)

    expect(openStream).toHaveBeenCalledTimes(4)
  })

  it('refreshes everything on screen when the channel comes back after a gap', async () => {
    const first = controllableStream()
    const second = controllableStream()
    const responses = [first.response, second.response]
    vi.spyOn(Math, 'random').mockReturnValue(1)
    const { invalidatedKeys } = renderProvider(() => Promise.resolve(responses.shift() as Response))
    await flush()
    first.end()
    await flush()
    expect(invalidatedKeys()).toEqual([])

    await advance(1_000)

    expect(invalidatedKeys()).toEqual([undefined]) // `invalidateQueries()`: every key
  })

  it('reports offline when the browser loses the internet and reconnects when it is back', async () => {
    const openStream = vi
      .fn<(signal: AbortSignal) => Promise<Response>>()
      .mockRejectedValueOnce(new Error('sin red'))
      .mockResolvedValue(controllableStream().response)
    renderProvider(openStream)
    await flush()

    act(() => {
      setOnline(false)
    })
    expect(screen.getByText(/^offline/)).toBeInTheDocument()

    act(() => {
      setOnline(true)
    })
    await flush()

    expect(openStream).toHaveBeenCalledTimes(2) // no 30 s wait
    expect(screen.getByText('connected / sin polling')).toBeInTheDocument()
  })

  it('closes the channel when it is unmounted', async () => {
    const stream = controllableStream()
    let signal: AbortSignal | undefined
    const queryClient = new QueryClient()
    const { unmount } = render(
      <QueryClientProvider client={queryClient}>
        <RealtimeProvider
          openStream={(abort) => {
            signal = abort
            return Promise.resolve(stream.response)
          }}
        >
          <Probe />
        </RealtimeProvider>
      </QueryClientProvider>,
    )
    await flush()

    unmount()

    expect(signal?.aborted).toBe(true)
  })
})

describe('without a provider', () => {
  it('polls, as the screens did before the channel existed', () => {
    render(<Probe />)

    expect(screen.getByText('reconnecting / cada 30000 ms')).toBeInTheDocument()
  })
})
