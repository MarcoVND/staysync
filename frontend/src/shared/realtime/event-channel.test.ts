import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { createEventChannel, STABLE_CONNECTION_MS, type ChannelStatus } from './event-channel'
import type { RealtimeEvent } from './events'
import { controllableStream, flush, serverEvent } from './test-streams'

describe('createEventChannel', () => {
  beforeEach(() => {
    vi.useFakeTimers()
  })
  afterEach(() => {
    vi.useRealTimers()
  })

  function setup(openStream: (signal: AbortSignal) => Promise<Response>) {
    const events: RealtimeEvent[] = []
    const statuses: ChannelStatus[] = []
    const onResync = vi.fn()
    const channel = createEventChannel({
      openStream,
      onEvent: (event) => events.push(event),
      onStatusChange: (status) => statuses.push(status),
      onResync,
      random: () => 1, // no jitter: the wait is the whole step
    })
    return { channel, events, statuses, onResync }
  }

  it('is connected when the stream opens and delivers the events it reads', async () => {
    const stream = controllableStream()
    const { channel, events, statuses, onResync } = setup(() => Promise.resolve(stream.response))

    channel.start()
    await flush()
    stream.write(': connected\n\n')
    stream.write(serverEvent('reservation.changed', 4, { data: { status: 'confirmed' } }))
    await flush()

    expect(statuses).toEqual(['connected'])
    expect(events).toMatchObject([
      {
        type: 'reservation.changed',
        entity_id: 4,
        data: { status: 'confirmed' },
      },
    ])
    expect(onResync).not.toHaveBeenCalled()
    channel.stop()
  })

  it('ignores what is not one of the events of the contract', async () => {
    const stream = controllableStream()
    const { channel, events } = setup(() => Promise.resolve(stream.response))

    channel.start()
    await flush()
    stream.write('data: no es json\n\n')
    stream.write(serverEvent('otra.cosa', 1))
    await flush()

    expect(events).toEqual([])
    channel.stop()
  })

  it('retries with a growing wait while it cannot connect, and starts over once it does', async () => {
    const opened = controllableStream()
    const attempts: number[] = []
    const openStream = vi.fn(() => {
      attempts.push(Date.now())
      return attempts.length <= 3
        ? Promise.reject(new Error('sin red'))
        : Promise.resolve(opened.response)
    })
    const { channel, statuses } = setup(openStream)
    const start = Date.now()

    channel.start()
    await flush()
    expect(openStream).toHaveBeenCalledTimes(1)
    await vi.advanceTimersByTimeAsync(999)
    expect(openStream).toHaveBeenCalledTimes(1)
    await vi.advanceTimersByTimeAsync(1)
    expect(openStream).toHaveBeenCalledTimes(2)
    await vi.advanceTimersByTimeAsync(2_000)
    expect(openStream).toHaveBeenCalledTimes(3)
    await vi.advanceTimersByTimeAsync(4_000)
    expect(openStream).toHaveBeenCalledTimes(4)

    expect(attempts.map((at) => at - start)).toEqual([0, 1_000, 3_000, 7_000])
    expect(statuses).toEqual(['reconnecting', 'reconnecting', 'reconnecting', 'connected'])
    channel.stop()
  })

  it('caps the wait at 30 seconds', async () => {
    const openStream = vi.fn(() => Promise.reject(new Error('sin red')))
    const { channel } = setup(openStream)

    channel.start()
    // 1 + 2 + 4 + 8 + 16 s of waits, then 30 s each time.
    await vi.advanceTimersByTimeAsync(31_000)
    expect(openStream).toHaveBeenCalledTimes(6)
    await vi.advanceTimersByTimeAsync(29_999)
    expect(openStream).toHaveBeenCalledTimes(6)
    await vi.advanceTimersByTimeAsync(1)
    expect(openStream).toHaveBeenCalledTimes(7)
    channel.stop()
  })

  it('goes to reconnecting when the stream drops, reconnects and asks for a full refresh', async () => {
    const first = controllableStream()
    const second = controllableStream()
    const responses = [first.response, second.response]
    const { channel, statuses, onResync } = setup(() =>
      Promise.resolve(responses.shift() as Response),
    )

    channel.start()
    await flush()
    first.end()
    await flush()
    expect(statuses).toEqual(['connected', 'reconnecting'])
    expect(onResync).not.toHaveBeenCalled()

    await vi.advanceTimersByTimeAsync(1_000)

    expect(statuses).toEqual(['connected', 'reconnecting', 'connected'])
    expect(onResync).toHaveBeenCalledOnce()
    channel.stop()
  })

  it('reopens at once a stream that was healthy for a while and that the server ended', async () => {
    const first = controllableStream()
    const second = controllableStream()
    const responses = [first.response, second.response]
    const openStream = vi.fn(() => Promise.resolve(responses.shift() as Response))
    const { channel, statuses } = setup(openStream)

    channel.start()
    await flush()
    await vi.advanceTimersByTimeAsync(STABLE_CONNECTION_MS)
    first.end()
    await flush()

    expect(openStream).toHaveBeenCalledTimes(2)
    expect(statuses).toEqual(['connected', 'connected'])
    channel.stop()
  })

  it('retryNow skips the wait', async () => {
    const stream = controllableStream()
    const openStream = vi
      .fn<(signal: AbortSignal) => Promise<Response>>()
      .mockRejectedValueOnce(new Error('sin red'))
      .mockResolvedValue(stream.response)
    const { channel, statuses } = setup(openStream)

    channel.start()
    await flush()
    channel.retryNow()
    await flush()

    expect(openStream).toHaveBeenCalledTimes(2)
    expect(statuses).toEqual(['reconnecting', 'connected'])
    channel.stop()
  })

  it('stop aborts the stream and does not reconnect', async () => {
    const stream = controllableStream()
    let signal: AbortSignal | undefined
    const openStream = vi.fn((abort: AbortSignal) => {
      signal = abort
      return Promise.resolve(stream.response)
    })
    const { channel } = setup(openStream)

    channel.start()
    await flush()
    channel.stop()
    stream.end()
    await vi.advanceTimersByTimeAsync(60_000)

    expect(signal?.aborted).toBe(true)
    expect(openStream).toHaveBeenCalledTimes(1)
  })
})
