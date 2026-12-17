import { useEffect, useRef } from 'react'
import { useBlocker, type Blocker } from 'react-router'

/**
 * Warns before losing what was captured: leaving the page (a link, the back button) opens the
 * confirmation and closing the tab asks the browser. `allowLeaving()` lets the next navigation go
 * through (after saving), because the state that says «nothing to lose» is not rendered yet.
 */
export function useLeaveGuard(isDirty: boolean): {
  blocker: Blocker
  allowLeaving: () => void
} {
  const leavingAllowed = useRef(false)
  const blocker = useBlocker(
    ({ currentLocation, nextLocation }) =>
      isDirty && !leavingAllowed.current && currentLocation.pathname !== nextLocation.pathname,
  )

  useEffect(() => {
    if (!isDirty) return
    function warnBeforeUnload(event: BeforeUnloadEvent) {
      event.preventDefault()
    }
    window.addEventListener('beforeunload', warnBeforeUnload)
    return () => {
      window.removeEventListener('beforeunload', warnBeforeUnload)
    }
  }, [isDirty])

  return {
    blocker,
    allowLeaving: () => {
      leavingAllowed.current = true
    },
  }
}
