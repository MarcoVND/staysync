import { describe, expect, it } from 'vitest'

import { assignedByText, canAssign, formatElapsed, groupByStatus } from './cleaning-labels'
import { cleaningTask, NOW } from './cleaning-test-helpers'

const now = NOW.getTime()
const ago = (minutes: number) => new Date(now - minutes * 60_000).toISOString()

describe('formatElapsed', () => {
  it.each([
    [0, 'hace un momento'],
    [1, 'hace 1 min'],
    [59, 'hace 59 min'],
    [60, 'hace 1 h'],
    [130, 'hace 2 h 10 min'],
    [24 * 60, 'hace 1 día'],
    [3 * 24 * 60 + 5, 'hace 3 días'],
  ])('writes %i minutes as «%s»', (minutes, text) => {
    expect(formatElapsed(ago(minutes), now)).toBe(text)
  })

  it('never writes a negative time when the clock of the phone is behind', () => {
    expect(formatElapsed(ago(-5), now)).toBe('hace un momento')
  })
})

describe('assignedByText', () => {
  it('names who assigned, says the employee took it, or nothing without a responsible', () => {
    const mari = { id: 5, full_name: 'Mari' }
    const rosa = { id: 1, full_name: 'Rosa' }

    expect(assignedByText(cleaningTask({ assignee: mari, assigned_by: rosa }))).toBe('Rosa')
    expect(assignedByText(cleaningTask({ assignee: mari, assigned_by: null }))).toBe(
      'La tomó el empleado',
    )
    expect(assignedByText(cleaningTask())).toBeNull()
  })
})

describe('groupByStatus and canAssign', () => {
  it('puts each task in its column, and only pending and assigned ones can be given', () => {
    const grouped = groupByStatus([
      cleaningTask({ id: 1, status: 'pending' }),
      cleaningTask({ id: 2, status: 'done' }),
      cleaningTask({ id: 3, status: 'pending' }),
    ])

    expect(grouped.pending.map((task) => task.id)).toEqual([1, 3])
    expect(grouped.done.map((task) => task.id)).toEqual([2])
    expect(grouped.assigned).toEqual([])
    expect(
      (['pending', 'assigned', 'in_progress', 'done'] as const).filter((status) =>
        canAssign(status),
      ),
    ).toEqual(['pending', 'assigned'])
  })
})
