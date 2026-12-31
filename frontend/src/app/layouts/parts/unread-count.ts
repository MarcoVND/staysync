const MAX_VISIBLE_COUNT = 99

/** What the badge shows: from 100 on, «99+». */
export function visibleCount(count: number): string {
  return count > MAX_VISIBLE_COUNT ? `${String(MAX_VISIBLE_COUNT)}+` : String(count)
}
