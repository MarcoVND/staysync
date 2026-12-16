/** Error envelope returned by every failing endpoint of the API. */
export interface ApiErrorEnvelope {
  code: string
  message: string
  details: Record<string, unknown> | null
}

export const UNKNOWN_ERROR_CODE = 'unknown_error'

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function isErrorEnvelope(body: unknown): body is ApiErrorEnvelope {
  return (
    isRecord(body) &&
    typeof body.code === 'string' &&
    typeof body.message === 'string' &&
    (body.details === null || body.details === undefined || isRecord(body.details))
  )
}

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly details: Record<string, unknown> | null
  readonly body: unknown

  constructor(status: number, body: unknown) {
    const envelope = isErrorEnvelope(body) ? body : undefined
    super(envelope?.message ?? `La API respondió con el código ${status}.`)
    this.name = 'ApiError'
    this.status = status
    this.code = envelope?.code ?? UNKNOWN_ERROR_CODE
    this.details = envelope?.details ?? null
    this.body = body
  }

  /** First message of a field in `details` (422 and 409 answers), if there is one. */
  fieldMessage(field: string): string | undefined {
    const messages = this.details?.[field]
    return Array.isArray(messages) && typeof messages[0] === 'string' ? messages[0] : undefined
  }
}
