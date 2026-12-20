import { createContext, useContext, useEffect, useRef } from 'react'

import type { RealtimeEvent, RealtimeEventType } from './events'

/** `connected`: the channel is open. `reconnecting`: it is down and retrying. `offline`: the browser has no internet. */
export type ConnectionStatus = 'connected' | 'reconnecting' | 'offline'

/** How often the screens ask the API again while the channel is not connected. */
export const FALLBACK_POLLING_INTERVAL_MS = 30_000

export type RealtimeHandler = (event: RealtimeEvent) => void
export type RealtimeSubscribe = (type: RealtimeEventType, handler: RealtimeHandler) => () => void

// Without a provider (public pages, isolated tests) nothing is connected: the screens poll as before.
export const StatusContext = createContext<ConnectionStatus>('reconnecting')
export const SubscribeContext = createContext<RealtimeSubscribe>(() => () => undefined)

export function useRealtimeStatus(): ConnectionStatus {
  return useContext(StatusContext)
}

/** Runs `handler` for each event of `type` while the component is mounted (extension point: HU-46 for `notification.created`). */
export function useRealtimeEvent(type: RealtimeEventType, handler: RealtimeHandler) {
  const subscribe = useContext(SubscribeContext)
  const latest = useRef(handler)
  useEffect(() => {
    latest.current = handler
  })
  useEffect(
    () =>
      subscribe(type, (event) => {
        latest.current(event)
      }),
    [subscribe, type],
  )
}

/**
 * `refetchInterval` of the queries that must stay fresh: nothing while the channel is connected (the
 * events refresh them), every 30 s while it is down.
 */
export function useFallbackPolling(): number | false {
  return useRealtimeStatus() === 'connected' ? false : FALLBACK_POLLING_INTERVAL_MS
}
