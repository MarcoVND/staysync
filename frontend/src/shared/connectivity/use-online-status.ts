import { useSyncExternalStore } from 'react'

/** What the banner says and the reason a save button gives while there is no internet. */
export const OFFLINE_MESSAGE = 'Sin conexión: no se pueden hacer cambios'

function subscribe(onChange: () => void) {
  window.addEventListener('online', onChange)
  window.addEventListener('offline', onChange)
  return () => {
    window.removeEventListener('online', onChange)
    window.removeEventListener('offline', onChange)
  }
}

/**
 * Whether the browser has internet (`navigator.onLine` and the `online` / `offline` events).
 *
 * Only this decides «offline»: a realtime channel that is down while the browser is online is
 * usually a restart of the server, and the user can still save (the screens poll meanwhile).
 */
export function useOnlineStatus(): boolean {
  return useSyncExternalStore(
    subscribe,
    () => navigator.onLine,
    () => true,
  )
}

/** False without internet: every button that saves is disabled (`Button` does it by itself). */
export function useCanMutate(): boolean {
  return useOnlineStatus()
}
