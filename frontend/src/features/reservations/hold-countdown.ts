import { useEffect, useState } from 'react'

const SECOND_MS = 1000
const MINUTE_SECONDS = 60
const HOUR_SECONDS = 3600
const DAY_SECONDS = 86400

/** «2 d 3 h», «3 h 20 min», «12 min 05 s»: what is left until `expiresAt`, or null once it has passed. */
export function formatTimeLeft(expiresAt: string, now: number): string | null {
  const seconds = Math.floor((new Date(expiresAt).getTime() - now) / SECOND_MS)
  if (seconds <= 0) return null
  const days = Math.floor(seconds / DAY_SECONDS)
  const hours = Math.floor((seconds % DAY_SECONDS) / HOUR_SECONDS)
  const minutes = Math.floor((seconds % HOUR_SECONDS) / MINUTE_SECONDS)
  const rest = seconds % MINUTE_SECONDS
  if (days > 0) return `${String(days)} d ${String(hours)} h`
  if (hours > 0) return `${String(hours)} h ${String(minutes)} min`
  return `${String(minutes)} min ${String(rest).padStart(2, '0')} s`
}

/** The current time in ms, refreshed every second. */
export function useNow(): number {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const timer = window.setInterval(() => {
      setNow(Date.now())
    }, SECOND_MS)
    return () => {
      window.clearInterval(timer)
    }
  }, [])
  return now
}
