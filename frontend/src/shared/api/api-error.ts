export class ApiError extends Error {
  readonly status: number
  readonly body: unknown

  constructor(status: number, body: unknown, message = `La API respondió con el código ${status}.`) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.body = body
  }
}
