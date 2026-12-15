/** Same minimum as the API (`MIN_PASSWORD_LENGTH`). */
export const MIN_PASSWORD_LENGTH = 10

export type PasswordStrengthLevel = 'empty' | 'too-short' | 'acceptable' | 'good' | 'strong'

export interface PasswordStrength {
  level: PasswordStrengthLevel
  /** 0 to 4: how many segments of the indicator are filled. */
  filledSegments: number
  /** The minimum length is met; the form can be sent. */
  meetsMinimum: boolean
  label: string
}

const LABELS: Record<PasswordStrengthLevel, string> = {
  empty: 'Muy corta',
  'too-short': 'Muy corta',
  acceptable: 'Aceptable',
  good: 'Buena',
  strong: 'Fuerte',
}

const GOOD_LENGTH = 12
const STRONG_LENGTH = 14
const GOOD_VARIETY = 3
const STRONG_VARIETY = 3

function varietyOf(password: string): number {
  return [/[a-záéíóúñ]/, /[A-ZÁÉÍÓÚÑ]/, /\d/, /[^\p{L}\d]/u].filter((pattern) => pattern.test(password))
    .length
}

/** Length is what counts (it is the only rule of the API); variety only raises the label. */
export function evaluatePassword(password: string): PasswordStrength {
  const length = password.length
  const variety = varietyOf(password)
  let level: PasswordStrengthLevel
  if (length === 0) level = 'empty'
  else if (length < MIN_PASSWORD_LENGTH) level = 'too-short'
  else if (length >= STRONG_LENGTH && variety >= STRONG_VARIETY) level = 'strong'
  else if (length >= GOOD_LENGTH && variety >= GOOD_VARIETY) level = 'good'
  else level = 'acceptable'

  const filledSegments = { empty: 0, 'too-short': 1, acceptable: 2, good: 3, strong: 4 }[level]
  return { level, filledSegments, meetsMinimum: length >= MIN_PASSWORD_LENGTH, label: LABELS[level] }
}
