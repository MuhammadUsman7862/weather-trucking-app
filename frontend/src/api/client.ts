import type { ApiErrorBody, ErrorCode } from './types'

/**
 * Base URL of the API. Empty means same origin, which in development is the
 * Vite proxy to Django (see vite.config.ts). Set VITE_API_BASE_URL when the
 * frontend and backend are hosted apart, e.g. https://api.example.com.
 */
export const API_BASE = `${(import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/+$/, '')}/api/v1`

/** Planning a long trip with a cold cache can take a while; heatmaps too. */
export const DEFAULT_TIMEOUT_MS = 60_000

export class ApiRequestError extends Error {
  readonly status: number
  readonly code: ErrorCode
  readonly field?: string
  readonly details?: ApiErrorBody['error']['details']
  readonly retryAfterS?: number

  constructor(init: {
    status: number
    code: ErrorCode
    message: string
    field?: string
    details?: ApiErrorBody['error']['details']
    retryAfterS?: number
  }) {
    super(init.message)
    this.name = 'ApiRequestError'
    this.status = init.status
    this.code = init.code
    this.field = init.field
    this.details = init.details
    this.retryAfterS = init.retryAfterS
  }
}

export function isAbortError(err: unknown): boolean {
  return err instanceof DOMException && err.name === 'AbortError'
}

interface RequestOptions {
  method?: 'GET' | 'POST'
  body?: unknown
  query?: Record<string, string | number | undefined>
  signal?: AbortSignal
  timeoutMs?: number
}

export async function request<T>(path: string, opts: RequestOptions = {}): Promise<T> {
  const { method = 'GET', body, query, signal, timeoutMs = DEFAULT_TIMEOUT_MS } = opts

  let url = `${API_BASE}${path}`
  if (query) {
    const params = new URLSearchParams()
    for (const [k, v] of Object.entries(query)) if (v !== undefined) params.set(k, String(v))
    const qs = params.toString()
    if (qs) url += `?${qs}`
  }

  // One signal that fires on the caller's abort or on our timeout.
  const controller = new AbortController()
  let timedOut = false
  const timer = setTimeout(() => {
    timedOut = true
    controller.abort()
  }, timeoutMs)
  const onAbort = () => controller.abort()
  if (signal) {
    if (signal.aborted) controller.abort()
    else signal.addEventListener('abort', onAbort, { once: true })
  }

  let res: Response
  try {
    res = await fetch(url, {
      method,
      headers: {
        Accept: 'application/json',
        ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
      },
      body: body !== undefined ? JSON.stringify(body) : undefined,
      signal: controller.signal,
    })
  } catch (err) {
    if (timedOut) {
      throw new ApiRequestError({
        status: 0,
        code: 'timeout',
        message: `The server took longer than ${Math.round(timeoutMs / 1000)} seconds to answer.`,
      })
    }
    if (isAbortError(err)) throw err
    throw new ApiRequestError({
      status: 0,
      code: 'network_error',
      message: 'Could not reach the routing server. Check your connection and try again.',
    })
  } finally {
    clearTimeout(timer)
    signal?.removeEventListener('abort', onAbort)
  }

  const payload = await readJson(res)
  if (res.ok) {
    if (payload === undefined) {
      throw new ApiRequestError({ status: res.status, code: 'bad_response', message: 'The server sent an unreadable answer.' })
    }
    return payload as T
  }
  throw toApiError(res, payload)
}

async function readJson(res: Response): Promise<unknown> {
  const text = await res.text().catch(() => '')
  if (!text) return undefined
  try {
    return JSON.parse(text)
  } catch {
    return undefined
  }
}

function toApiError(res: Response, payload: unknown): ApiRequestError {
  const retryHeader = res.headers.get('Retry-After')
  const retryAfterS = retryHeader && /^\d+$/.test(retryHeader) ? Number(retryHeader) : undefined
  if (isErrorBody(payload)) {
    const { code, message, field, details } = payload.error
    return new ApiRequestError({ status: res.status, code, message, field, details, retryAfterS })
  }
  return new ApiRequestError({
    status: res.status,
    code: res.status >= 500 ? 'internal_error' : 'bad_response',
    message: `The server answered with HTTP ${res.status}.`,
    retryAfterS,
  })
}

function isErrorBody(v: unknown): v is ApiErrorBody {
  if (typeof v !== 'object' || v === null || !('error' in v)) return false
  const e = (v as { error: unknown }).error
  return typeof e === 'object' && e !== null && typeof (e as { code?: unknown }).code === 'string'
}
