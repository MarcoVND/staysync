import { describe, expect, it } from 'vitest'

import { reconnectDelay } from './reconnect-delay'

describe('reconnectDelay', () => {
  it('doubles from 1 s up to the 30 s cap', () => {
    const noJitter = () => 1 // the top of each range
    expect([0, 1, 2, 3, 4, 5, 6, 10].map((attempt) => reconnectDelay(attempt, noJitter))).toEqual([
      1_000, 2_000, 4_000, 8_000, 16_000, 30_000, 30_000, 30_000,
    ])
  })

  it('is between half and the whole of the step, so the screens do not retry together', () => {
    expect(reconnectDelay(3, () => 0)).toBe(4_000)
    expect(reconnectDelay(3, () => 0.5)).toBe(6_000)
    expect(reconnectDelay(3, () => 0.999)).toBeLessThanOrEqual(8_000)
    expect(reconnectDelay(20, () => 0)).toBe(15_000)
  })
})
