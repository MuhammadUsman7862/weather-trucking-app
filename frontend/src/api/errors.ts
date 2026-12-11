import { ApiRequestError } from './client'
import type { PickedPlace } from './types'

export interface ErrorView {
  title: string
  message: string
  /** Whether trying the same request again might work. */
  retryable: boolean
  retryAfterS?: number
  /** For an ambiguous place: the matches the driver can pick from. */
  candidates?: PickedPlace[]
  /** Raw server field, e.g. "origin" or "load_weight_lb". */
  field?: string
  code: string
}

const TITLES: Record<string, string> = {
  validation_error: 'Check the trip details',
  invalid_json: 'The request could not be read',
  geocode_not_found: 'Place not found',
  geocode_ambiguous: 'Which place did you mean?',
  no_truck_route: 'No legal truck route',
  departure_out_of_range: 'Departure time out of range',
  rate_limited: 'Too many requests',
  provider_error: 'Map or weather service unavailable',
  provider_not_configured: 'Server not set up for live data',
  internal_error: 'Something went wrong on the server',
  network_error: 'Cannot reach the server',
  timeout: 'The server is taking too long',
  bad_response: 'Unexpected answer from the server',
  not_found: 'Trip not found',
}

const RETRYABLE = new Set(['rate_limited', 'provider_error', 'internal_error', 'network_error', 'timeout', 'bad_response'])

export function describeError(err: unknown): ErrorView {
  if (err instanceof ApiRequestError) {
    let message = err.message
    if (err.code === 'no_truck_route') {
      message += ' Try a nearby origin or destination on a truck-legal road, or a lighter load.'
    }
    if (err.code === 'rate_limited' && err.retryAfterS) {
      message = `Too many plans in a short time. Try again in ${formatWait(err.retryAfterS)}.`
    }
    return {
      title: TITLES[err.code] ?? 'Request failed',
      message,
      retryable: RETRYABLE.has(err.code),
      retryAfterS: err.retryAfterS,
      candidates: err.code === 'geocode_ambiguous' ? err.details?.candidates : undefined,
      field: err.field,
      code: err.code,
    }
  }
  return {
    title: 'Something went wrong',
    message: err instanceof Error ? err.message : 'An unexpected error occurred.',
    retryable: true,
    code: 'unknown',
  }
}

function formatWait(s: number): string {
  if (s < 90) return `${s} seconds`
  const m = Math.ceil(s / 60)
  return m < 90 ? `${m} minutes` : `${Math.ceil(m / 60)} hours`
}
