import { reconnectDelay } from './reconnect-delay'
import { parseRealtimeEvent, type RealtimeEvent } from './events'
import { readServerSentEvents } from './sse-parser'

/** `connected`: the stream is open. `reconnecting`: it is not (yet, or any more): the screens poll. */
export type ChannelStatus = 'connected' | 'reconnecting'

/** A connection that lasted this long was healthy: the next reconnection does not wait. */
export const STABLE_CONNECTION_MS = 10_000

export interface EventChannelOptions {
  /** Opens `GET /api/eventos` with the session; rejects when the server cannot be reached or refuses. */
  openStream: (signal: AbortSignal) => Promise<Response>
  onEvent: (event: RealtimeEvent) => void
  onStatusChange: (status: ChannelStatus) => void
  /** The channel is open again after a gap: events may have been missed. Not called the first time. */
  onResync: () => void
  random?: () => number
  now?: () => number
}

export interface EventChannel {
  start: () => void
  stop: () => void
  /** Do not wait for the backoff (the browser got internet back). */
  retryNow: () => void
}

/**
 * The connection with the realtime channel, outside React so it is easy to test.
 *
 * It opens the stream and reads the events. When the stream fails or ends it reconnects with an
 * exponential wait (1 s to 30 s, with jitter); a stream that was healthy for a while and that the
 * server ended (its access token expired) is reopened at once. The wait starts over after each
 * successful connection that lasted.
 */
export function createEventChannel(options: EventChannelOptions): EventChannel {
  const { openStream, onEvent, onStatusChange, onResync, random = Math.random } = options
  const now = options.now ?? (() => Date.now())
  let controller: AbortController | null = null
  let stopped = true
  let wakeUp: (() => void) | null = null
  let hasConnected = false

  function sleep(milliseconds: number, signal: AbortSignal): Promise<void> {
    return new Promise((resolve) => {
      const finish = () => {
        clearTimeout(timer)
        wakeUp = null
        signal.removeEventListener('abort', finish)
        resolve()
      }
      const timer = setTimeout(finish, milliseconds)
      wakeUp = finish
      signal.addEventListener('abort', finish)
    })
  }

  async function run(signal: AbortSignal) {
    let attempt = 0
    while (!signal.aborted) {
      const openedAt = now()
      let opened = false
      try {
        const response = await openStream(signal)
        if (response.body === null) throw new Error('The channel has no body.')
        opened = true
        onStatusChange('connected')
        if (hasConnected) onResync()
        hasConnected = true
        await readServerSentEvents(response.body, (message) => {
          const event = parseRealtimeEvent(message.data)
          if (event) onEvent(event)
        })
      } catch {
        // Failed to open or the connection dropped: reconnect below (unless it was us who stopped).
      }
      if (signal.aborted) return
      const lasted = opened && now() - openedAt >= STABLE_CONNECTION_MS
      if (lasted) {
        attempt = 0
        continue
      }
      onStatusChange('reconnecting')
      await sleep(reconnectDelay(attempt, random), signal)
      attempt += 1
    }
  }

  return {
    start() {
      if (!stopped) return
      stopped = false
      controller = new AbortController()
      void run(controller.signal)
    },
    stop() {
      stopped = true
      controller?.abort()
      controller = null
    },
    retryNow() {
      wakeUp?.()
    },
  }
}
