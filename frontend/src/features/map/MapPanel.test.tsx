import { render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { jsonResponse, makePlan } from '../../test/fixtures'
import { MapPanel } from './MapPanel'
import type { MapViewProps } from './MapView'

const seen: MapViewProps[] = []
vi.mock('./MapView', () => ({
  default: (p: MapViewProps) => {
    seen.push(p)
    return <div data-testid="map" data-hour={p.hour} data-heat={p.heatmap ? 'yes' : 'no'} />
  },
}))

const heat = {
  trip_id: 't', start_utc: '2026-12-11T15:00:00Z', hour_from: 0, hour_to: 2,
  times_utc: ['2026-12-11T15:00:00Z', '2026-12-11T16:00:00Z', '2026-12-11T17:00:00Z'],
  grid: { cell_deg: 0.5, buffer_mi: 25, corridor_points: 1, total_points: 1 },
  points: { lat: [40], lng: [-100] }, routes: [], frames: { risk: [[0], [1], [2]] },
  encoding: {}, data_source: 'mock', warnings: [],
}

describe('MapPanel', () => {
  it('shows a placeholder before a plan', () => {
    render(<MapPanel plan={null} selectedRouteId={null} onSelectRoute={() => {}} />)
    expect(screen.getByText(/Plan a trip to see/)).toBeInTheDocument()
  })

  it('loads the heatmap for the trip and labels hours in the origin time zone', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(heat))
    vi.stubGlobal('fetch', fetchMock)
    render(<MapPanel plan={makePlan()} selectedRouteId="r1" onSelectRoute={() => {}} />)
    await waitFor(() => expect(screen.getByTestId('map').dataset.heat).toBe('yes'))
    expect(String(fetchMock.mock.calls[0][0])).toContain('/trips/00000000-0000-0000-0000-000000000001/heatmap?hours=0-48')
    expect(screen.getByRole('slider')).toHaveAttribute('max', '2')
    expect(screen.getByText(/Fri, 8:00 AM MST/)).toBeInTheDocument()
    expect(screen.getByText('Simulated')).toBeInTheDocument()
  })

  it('reports a heatmap failure with a retry, and keeps the map', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(jsonResponse({ error: { code: 'not_found', message: 'Trip not found or expired.' } }, 404)))
    render(<MapPanel plan={makePlan()} selectedRouteId="r1" onSelectRoute={() => {}} />)
    expect(await screen.findByText(/Corridor weather unavailable: Trip not found/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
    expect(screen.getByTestId('map')).toBeInTheDocument()
  })
})
