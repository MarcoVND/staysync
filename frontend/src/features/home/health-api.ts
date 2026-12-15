import { ApiError, apiGet } from '../../shared/api'

export interface HealthResponse {
  status: 'ok' | 'degraded'
  version: string
  database: 'ok' | 'error'
}

const SERVICE_UNAVAILABLE = 503

/** The API answers 503 with the same body when the database is down: that is a result, not a failure. */
export async function fetchHealth(): Promise<HealthResponse> {
  try {
    return await apiGet<HealthResponse>('/health')
  } catch (error) {
    if (error instanceof ApiError && error.status === SERVICE_UNAVAILABLE) {
      return error.body as HealthResponse
    }
    throw error
  }
}
