export const RECONNECT_BASE_DELAY_MS = 1_000
export const RECONNECT_MAX_DELAY_MS = 30_000

/**
 * Wait before reconnection number `attempt` (0 is the first): 1 s, 2 s, 4 s... up to 30 s, each one
 * between half and the whole of that value so many screens do not retry together («equal jitter»).
 * `random` returns a number in [0, 1).
 */
export function reconnectDelay(attempt: number, random: () => number = Math.random): number {
  const ceiling = Math.min(RECONNECT_BASE_DELAY_MS * 2 ** attempt, RECONNECT_MAX_DELAY_MS)
  return Math.round(ceiling / 2 + (random() * ceiling) / 2)
}
