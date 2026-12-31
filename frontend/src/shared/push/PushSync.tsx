import { useEffect } from 'react'

import { hotelSessionStore, setLogoutCleanup, useSession } from '../auth'
import { deactivatePush, syncPush } from './push-device'

/** Keeps the pushes of this browser tied to the session: saved for the signed-in user, removed at logout. */
export function PushSync() {
  const userId = useSession(hotelSessionStore)?.user.id

  useEffect(() => {
    if (userId === undefined) return
    syncPush().catch(() => {
      // It is tried again the next time the app opens; «Mi cuenta» shows the real state.
    })
  }, [userId])

  useEffect(() => {
    setLogoutCleanup(deactivatePush)
    return () => {
      setLogoutCleanup(null)
    }
  }, [])

  return null
}
