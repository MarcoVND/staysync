/**
 * True when the request never reached the API (offline, server down, DNS) or a code chunk could not
 * be downloaded: `fetch` rejects with a `TypeError` then, while API failures are `ApiError`s.
 */
export function isConnectionError(error: unknown): boolean {
  if (typeof navigator !== 'undefined' && !navigator.onLine) return true
  return (
    error instanceof TypeError ||
    (error instanceof Error && error.message.startsWith('Failed to fetch dynamically imported module'))
  )
}
