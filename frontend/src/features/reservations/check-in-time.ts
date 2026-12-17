/** The arrival is captured on the wall clock of the hotel: these helpers convert it to and from the instant the API stores. */

type WallClockPart = 'year' | 'month' | 'day' | 'hour' | 'minute'

function wallClockParts(instant: Date, timeZone: string): Record<WallClockPart, string> {
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone,
    hourCycle: 'h23',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  }).formatToParts(instant)
  const value = (type: string) => parts.find((part) => part.type === type)?.value ?? '00'
  return {
    year: value('year'),
    month: value('month'),
    day: value('day'),
    hour: value('hour'),
    minute: value('minute'),
  }
}

/** `YYYY-MM-DDTHH:mm` of the instant on the clock of `timeZone`: the value of a `datetime-local` input. */
export function toHotelLocalInput(instant: Date, timeZone: string): string {
  const { year, month, day, hour, minute } = wallClockParts(instant, timeZone)
  return `${year}-${month}-${day}T${hour}:${minute}`
}

/** The instant (ISO, UTC) whose wall clock in `timeZone` reads `localValue` (`YYYY-MM-DDTHH:mm`); null if it is not a date. */
export function fromHotelLocalInput(localValue: string, timeZone: string): string | null {
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(localValue)) return null
  const asUtc = new Date(`${localValue}:00Z`)
  if (Number.isNaN(asUtc.getTime())) return null
  // The wall clock of the guess tells how far the zone is from UTC at that moment; one correction is
  // enough except across a change of offset, where a second one settles it.
  let guess = asUtc
  for (let attempt = 0; attempt < 2; attempt += 1) {
    const shown = new Date(`${toHotelLocalInput(guess, timeZone)}:00Z`)
    guess = new Date(guess.getTime() + (asUtc.getTime() - shown.getTime()))
  }
  return guess.toISOString()
}
