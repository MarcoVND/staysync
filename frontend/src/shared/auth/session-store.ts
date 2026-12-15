/** An authenticated session kept ONLY in memory: never in localStorage, sessionStorage or a cookie. */
export interface Session<TUser> {
  accessToken: string
  user: TUser
}

export interface SessionStore<TUser> {
  getSession: () => Session<TUser> | null
  setSession: (session: Session<TUser>) => void
  clear: () => void
  subscribe: (listener: () => void) => () => void
}

/**
 * Creates an independent in-memory store. The hotel app and the admin panel each get their own
 * instance, so their sessions can never mix.
 */
export function createSessionStore<TUser>(): SessionStore<TUser> {
  let current: Session<TUser> | null = null
  const listeners = new Set<() => void>()

  function change(next: Session<TUser> | null) {
    current = next
    listeners.forEach((listener) => {
      listener()
    })
  }

  return {
    getSession: () => current,
    setSession: (session) => {
      change(session)
    },
    clear: () => {
      change(null)
    },
    subscribe: (listener) => {
      listeners.add(listener)
      return () => {
        listeners.delete(listener)
      }
    },
  }
}
