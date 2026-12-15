import { useSyncExternalStore } from 'react'

import type { Session, SessionStore } from './session-store'

export function useSession<TUser>(store: SessionStore<TUser>): Session<TUser> | null {
  return useSyncExternalStore(store.subscribe, store.getSession)
}
