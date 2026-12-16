import { describe, expect, it } from 'vitest'

/**
 * HU-09: the category (`room` or `apartment`) only changes the label. This walks the source of the
 * app and fails if any file other than the room-kind module branches on it.
 */
const sources = import.meta.glob(['../../**/*.ts', '../../**/*.tsx', '!../../**/*.test.*'], {
  query: '?raw',
  import: 'default',
  eager: true,
}) as Record<string, string>

// A comparison of a category with «room» or «apartment» (the list filters compare with the value
// the user picked, which is a variable, not a rule).
const BRANCHES_ON_CATEGORY =
  /category\s*(?:===|!==|==|!=)\s*['"](?:apartment|room)['"]|['"](?:apartment|room)['"]\s*(?:===|!==|==|!=)\s*\S*category/

describe('the category is only a label', () => {
  it('reads the source files', () => {
    expect(Object.keys(sources).length).toBeGreaterThan(50)
  })

  it('is not compared anywhere outside the room-kind module', () => {
    const offenders = Object.entries(sources)
      .filter(([path]) => path !== './room-kind.ts')
      .filter(([, content]) => BRANCHES_ON_CATEGORY.test(content))
      .map(([path]) => path)

    expect(offenders).toEqual([])
  })

  it('has exactly one place that tells an apartment from a room: roomKindMark', () => {
    const readers = Object.entries(sources)
      .filter(([, content]) => BRANCHES_ON_CATEGORY.test(content))
      .map(([path]) => path)

    expect(readers).toEqual(['./room-kind.ts'])
  })
})
