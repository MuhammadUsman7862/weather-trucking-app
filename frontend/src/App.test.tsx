import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import App from './App'

vi.mock('./features/map/MapView', () => ({ default: () => <div data-testid="map" /> }))
import { jsonResponse, makePlan } from './test/fixtures'

type Handler = (url: string, init?: RequestInit) => Response | Promise<Response>

function mockApi(handlers: Record<string, Handler>) {
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    const path = url.replace(/^\/api\/v1/, '').split('?')[0]
    const key = `${init?.method ?? 'GET'} ${path}`
    const h = handlers[key]
    if (!h) return jsonResponse({ error: { code: 'not_found', message: key } }, 404)
    return h(url, init)
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

const health: Handler = () =>
  jsonResponse({ status: 'ok', providers: { routing: ['mock'], geocoding: ['mock'], weather: ['mock'], mock_fallback: true } })

async function fillForm(user: ReturnType<typeof userEvent.setup>) {
  await user.type(screen.getByLabelText('Origin'), 'Denver, CO')
  await user.type(screen.getByLabelText('Destination'), 'Chicago, IL')
  await user.type(screen.getByLabelText('Load weight'), '42000')
}

describe('App', () => {
  it('shows inline errors and does not call the API when the form is invalid', async () => {
    const fetchMock = mockApi({ 'GET /health': health })
    const user = userEvent.setup()
    render(<App />)
    await user.click(screen.getByRole('button', { name: 'Plan routes' }))
    expect(await screen.findByText('Enter the origin.')).toBeInTheDocument()
    expect(screen.getByText('Enter the destination.')).toBeInTheDocument()
    expect(screen.getByText('Enter the load weight in pounds.')).toBeInTheDocument()
    expect(screen.getByLabelText('Origin')).toHaveFocus()
    expect(fetchMock.mock.calls.some(([u]) => String(u).includes('/trips/plan'))).toBe(false)
  })

  it('plans a trip, shows a loading state, then the ranked routes', async () => {
    let release!: () => void
    const gate = new Promise<void>((r) => (release = r))
    const fetchMock = mockApi({
      'GET /health': health,
      'GET /places/suggest': () => jsonResponse({ items: [], source: 'mock', warnings: [] }),
      'POST /trips/plan': async () => {
        await gate
        return jsonResponse(makePlan())
      },
    })
    const user = userEvent.setup()
    render(<App />)
    expect(await screen.findByText('Sample data')).toBeInTheDocument()

    await fillForm(user)
    await user.click(screen.getByRole('radio', { name: '10 mi' }))
    await user.click(screen.getByRole('button', { name: 'Plan routes' }))

    expect(await screen.findByText('Finding places…')).toBeInTheDocument()
    expect(screen.getByLabelText('Origin')).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Cancel' })).toBeInTheDocument()

    const call = fetchMock.mock.calls.find(([u]) => String(u).includes('/trips/plan'))!
    expect(JSON.parse(call[1]!.body as string)).toMatchObject({
      origin: { query: 'Denver, CO' },
      destination: { query: 'Chicago, IL' },
      load_weight_lb: 42000,
      interval_mi: 10,
    })

    release()
    const list = await screen.findByRole('list', { name: 'Routes, best first' })
    expect(within(list).getAllByRole('button')).toHaveLength(2)
    expect(within(list).getByText('Recommended')).toBeInTheDocument()
    expect(screen.getByText('Mile 75')).toBeInTheDocument()

    await user.click(within(list).getByText('via I-70'))
    expect(screen.getByText('Watch out on route 2')).toBeInTheDocument()
  })

  it('shows a server field error on the field and in a banner', async () => {
    mockApi({
      'GET /health': health,
      'GET /places/suggest': () => jsonResponse({ items: [], source: 'mock', warnings: [] }),
      'POST /trips/plan': () =>
        jsonResponse(
          { error: { code: 'departure_out_of_range', message: 'Departure is more than 15 minutes in the past.', field: 'departure_local' } },
          422,
        ),
    })
    const user = userEvent.setup()
    render(<App />)
    await fillForm(user)
    await user.click(screen.getByRole('button', { name: 'Plan routes' }))
    const alert = await screen.findByRole('alert')
    expect(within(alert).getByText('Departure time out of range')).toBeInTheDocument()
    expect(screen.getAllByText('Departure is more than 15 minutes in the past.')).toHaveLength(2)
    await waitFor(() => expect(screen.getByLabelText('Departure')).toHaveFocus())
    expect(within(alert).queryByRole('button', { name: 'Try again' })).not.toBeInTheDocument()
  })

  it('offers a retry when the server cannot be reached', async () => {
    let calls = 0
    mockApi({
      'GET /health': health,
      'GET /places/suggest': () => jsonResponse({ items: [], source: 'mock', warnings: [] }),
      'POST /trips/plan': () => {
        calls += 1
        if (calls === 1) throw new TypeError('Failed to fetch')
        return jsonResponse(makePlan())
      },
    })
    const user = userEvent.setup()
    render(<App />)
    await fillForm(user)
    await user.click(screen.getByRole('button', { name: 'Plan routes' }))
    const alert = await screen.findByRole('alert')
    expect(within(alert).getByText('Cannot reach the server')).toBeInTheDocument()
    await user.click(within(alert).getByRole('button', { name: 'Try again' }))
    expect(await screen.findByRole('list', { name: 'Routes, best first' })).toBeInTheDocument()
  })

  it('lets the driver pick a match for an ambiguous place and re-plans with its coordinates', async () => {
    const bodies: unknown[] = []
    mockApi({
      'GET /health': health,
      'GET /places/suggest': () => jsonResponse({ items: [], source: 'mock', warnings: [] }),
      'POST /trips/plan': (_u, init) => {
        bodies.push(JSON.parse(init!.body as string))
        if (bodies.length === 1) {
          return jsonResponse(
            {
              error: {
                code: 'geocode_ambiguous', message: "'Springfield' matches several places. Pick one.", field: 'origin',
                details: { candidates: [{ label: 'Springfield, IL', lat: 39.8, lng: -89.65 }, { label: 'Springfield, MO', lat: 37.2, lng: -93.29 }] },
              },
            },
            422,
          )
        }
        return jsonResponse(makePlan())
      },
    })
    const user = userEvent.setup()
    render(<App />)
    await user.type(screen.getByLabelText('Origin'), 'Springfield')
    await user.type(screen.getByLabelText('Destination'), 'Chicago, IL')
    await user.type(screen.getByLabelText('Load weight'), '30000')
    await user.click(screen.getByRole('button', { name: 'Plan routes' }))
    await user.click(await screen.findByRole('button', { name: 'Springfield, MO' }))
    await screen.findByRole('list', { name: 'Routes, best first' })
    expect(bodies[1]).toMatchObject({ origin: { label: 'Springfield, MO', lat: 37.2, lng: -93.29 } })
  })
})
