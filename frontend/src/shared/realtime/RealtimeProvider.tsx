import { useQueryClient } from '@tanstack/react-query'
import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'

import { hotelClient } from '../auth'
import { useOnlineStatus } from '../connectivity'
import { createEventChannel, type ChannelStatus } from './event-channel'
import type { RealtimeEventType } from './events'
import { invalidateEverything, invalidateForEvent } from './query-invalidation'
import {
  StatusContext,
  SubscribeContext,
  type ConnectionStatus,
  type RealtimeHandler,
  type RealtimeSubscribe,
} from './realtime-context'

const EVENTS_PATH = '/eventos'

export interface RealtimeProviderProps {
  children: ReactNode
  /** How the stream is opened: the authenticated `GET /api/eventos`. Tests pass their own. */
  openStream?: (signal: AbortSignal) => Promise<Response>
}

function openHotelEvents(signal: AbortSignal) {
  return hotelClient.openStream(EVENTS_PATH, { signal })
}

/**
 * Keeps the screens of the signed-in user in sync with the hotel through `GET /api/eventos`.
 *
 * Each event invalidates the queries it makes stale (`QUERY_KEYS_BY_EVENT`); after a gap in the
 * channel everything is invalidated. Components can listen to an event with `useRealtimeEvent`,
 * and read the state with `useRealtimeStatus` / `useFallbackPolling`.
 */
export function RealtimeProvider({
  children,
  openStream = openHotelEvents,
}: RealtimeProviderProps) {
  const queryClient = useQueryClient()
  const online = useOnlineStatus()
  const [channelStatus, setChannelStatus] = useState<ChannelStatus>('reconnecting')
  const handlers = useRef(new Map<RealtimeEventType, Set<RealtimeHandler>>())
  const retryNow = useRef<() => void>(() => undefined)

  useEffect(() => {
    const channel = createEventChannel({
      openStream,
      onStatusChange: setChannelStatus,
      onResync: () => {
        invalidateEverything(queryClient)
      },
      onEvent: (event) => {
        invalidateForEvent(queryClient, event)
        handlers.current.get(event.type)?.forEach((handler) => {
          handler(event)
        })
      },
    })
    retryNow.current = channel.retryNow
    channel.start()
    return () => {
      channel.stop()
      setChannelStatus('reconnecting')
    }
  }, [openStream, queryClient])

  useEffect(() => {
    if (online) retryNow.current()
  }, [online])

  const subscribe = useCallback<RealtimeSubscribe>((type, handler) => {
    const set = handlers.current.get(type) ?? new Set<RealtimeHandler>()
    set.add(handler)
    handlers.current.set(type, set)
    return () => {
      set.delete(handler)
    }
  }, [])

  const status: ConnectionStatus = !online ? 'offline' : channelStatus
  return (
    <SubscribeContext value={subscribe}>
      <StatusContext value={status}>{children}</StatusContext>
    </SubscribeContext>
  )
}
