import { describe, expect, it, vi } from 'vitest'
import { jsonResponse } from '../test/fixtures'
import { ApiRequestError, request } from './client'
import { describeError } from './errors'

describe('request', () => {
  it('sends JSON and returns the parsed body', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ ok: true }))
    vi.stubGlobal('fetch', fetchMock)
    await expect(request('/x', { method: 'POST', body: { a: 1 }, query: { q: 'den', skip: undefined } })).resolves.toEqual({ ok: true })
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('/api/v1/x?q=den')
    expect(init.body).toBe('{"a":1}')
    expect(init.headers['Content-Type']).toBe('application/json')
  })

  it('turns the error envelope into an ApiRequestError', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        jsonResponse({ error: { code: 'validation_error', message: 'Bad lat.', field: 'origin.lat' } }, 400),
      ),
    )
    const err = await request<never>('/x').catch((e: ApiRequestError) => e)
    expect(err).toBeInstanceOf(ApiRequestError)
    expect(err).toMatchObject({ status: 400, code: 'validation_error', field: 'origin.lat', message: 'Bad lat.' })
  })

  it('reads Retry-After on 429', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(jsonResponse({ error: { code: 'rate_limited', message: 'Slow down' } }, 429, { 'Retry-After': '120' })),
    )
    const err = await request<never>('/x').catch((e: ApiRequestError) => e)
    expect(err.retryAfterS).toBe(120)
    expect(describeError(err).message).toMatch(/2 minutes/)
  })

  it('handles a non-JSON error page', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('<h1>Bad gateway</h1>', { status: 502 })))
    const err = await request<never>('/x').catch((e: ApiRequestError) => e)
    expect(err).toMatchObject({ status: 502, code: 'internal_error' })
    expect(describeError(err).retryable).toBe(true)
  })

  it('reports network failures', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))
    const err = await request<never>('/x').catch((e: ApiRequestError) => e)
    expect(err).toMatchObject({ code: 'network_error' })
  })

  it('times out', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn((_url: string, init: RequestInit) =>
        new Promise((_, reject) => init.signal!.addEventListener('abort', () => reject(new DOMException('x', 'AbortError')))),
      ),
    )
    const err = await request<never>('/x', { timeoutMs: 10 }).catch((e) => e)
    expect(err).toMatchObject({ code: 'timeout' })
  })

  it('lets a caller abort pass through as an AbortError', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn((_url: string, init: RequestInit) =>
        new Promise((_, reject) => init.signal!.addEventListener('abort', () => reject(new DOMException('x', 'AbortError')))),
      ),
    )
    const c = new AbortController()
    const p = request('/x', { signal: c.signal })
    c.abort()
    await expect(p).rejects.toMatchObject({ name: 'AbortError' })
  })
})

describe('describeError', () => {
  it('exposes candidates for an ambiguous place', () => {
    const err = new ApiRequestError({
      status: 422, code: 'geocode_ambiguous', message: 'Pick one', field: 'origin',
      details: { candidates: [{ label: 'Springfield, IL', lat: 39.8, lng: -89.6 }] },
    })
    const v = describeError(err)
    expect(v.title).toMatch(/which place/i)
    expect(v.candidates).toHaveLength(1)
    expect(v.retryable).toBe(false)
  })
})
