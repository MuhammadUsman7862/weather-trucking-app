import { encode } from '@here/flexpolyline'
import { describe, expect, it } from 'vitest'
import type { Checkpoint, HeatmapResponse, RiskLevel } from '../../api/types'
import { makePlan, makeRoute } from '../../test/fixtures'
import { buildGeometries, checkpointHours, heatCells, planBounds, riskSegments, routeLines, truckAt } from './mapData'
import { packHeatmap } from './useHeatmap'

function cp(index: number, mile: number, level: RiskLevel, etaMin: number): Checkpoint {
  return {
    index, kind: index === 0 ? 'origin' : 'interval', distance_mi: mile, segment_mi: 0, lat: 0, lng: mile / 69,
    eta_utc: new Date(Date.UTC(2026, 11, 11, 15) + etaMin * 60_000).toISOString(), eta_local: '', timezone: 'UTC',
    weather: null, risk: { level, score: null, reasons: [] },
  }
}

// A straight 100-mile route along the equator with checkpoints at 0, 50, 100.
const route = makeRoute({
  id: 'r1',
  distance_mi: 100,
  polyline: encode({ precision: 5, thirdDim: 0, thirdDimPrecision: 0, polyline: [[0, 0], [0, 100 / 69.09]] }),
  checkpoints: [cp(0, 0, 'low', 0), cp(1, 50, 'severe', 60), cp(2, 100, 'severe', 120)],
})
const plan = makePlan({ routes: [route] })

describe('map data', () => {
  const [geom] = buildGeometries(plan)

  it('decodes route geometry and scales API miles to it', () => {
    expect(geom.line.coords.length).toBe(2)
    expect(geom.scale).toBeCloseTo(1, 2)
  })

  it('falls back to joining checkpoints when the polyline is unusable', () => {
    const [g] = buildGeometries(makePlan({ routes: [{ ...route, polyline: '' }] }))
    expect(g.line.coords).toHaveLength(3)
  })

  it('colours stretches by checkpoint, split at midpoints, merging equal neighbours', () => {
    const fc = riskSegments(route, geom)
    expect(fc.features.map((f) => f.properties.level)).toEqual(['low', 'severe'])
    // Low covers 0–25 mi (half way to the next checkpoint).
    const lowEnd = fc.features[0].geometry.coordinates.at(-1)![0]
    expect(lowEnd * 69.09).toBeCloseTo(25, 0)
  })

  it('flags the selected route', () => {
    expect(routeLines(plan, [geom], 'r1').features[0].properties.selected).toBe(true)
  })

  it('places the truck by time, and reports waiting and arrival', () => {
    const hours = checkpointHours(route, '2026-12-11T15:00:00Z')
    expect(hours).toEqual([0, 1, 2])
    expect(truckAt(route, geom, hours, 0.5).mile).toBeCloseTo(25)
    expect(truckAt(route, geom, hours, 0.5).status).toBe('driving')
    expect(truckAt(route, geom, hours, 5).status).toBe('arrived')
    expect(truckAt(route, geom, checkpointHours(route, '2026-12-11T14:00:00Z'), 0.5).status).toBe('waiting')
  })

  it('builds one square cell per corridor point with numeric ids', () => {
    const raw: HeatmapResponse = {
      trip_id: 't', start_utc: '2026-12-11T15:00:00Z', hour_from: 0, hour_to: 1, times_utc: ['a', 'b'],
      grid: { cell_deg: 0.5, buffer_mi: 25, corridor_points: 2, total_points: 3 },
      points: { lat: [10, 11, 12], lng: [20, 21, 22] }, routes: [],
      frames: { risk: [[0, 1, 2], [-1, 4, 3]] }, encoding: {}, data_source: 'mock', warnings: [],
    }
    const h = packHeatmap(raw)
    expect(h.frames.risk![1]).toBeInstanceOf(Int16Array)
    expect(Array.from(h.frames.risk![1])).toEqual([-1, 4, 3])
    const cells = heatCells(h)
    expect(cells.features.map((f) => f.id)).toEqual([0, 1])
    expect(cells.features[0].geometry.coordinates[0][0]).toEqual([19.75, 9.75])
  })

  it('bounds every route', () => {
    const p = makePlan({ routes: [makeRoute({ bbox: [-105, 39, -90, 41] }), makeRoute({ id: 'r2', bbox: [-100, 35, -87, 42] })] })
    expect(planBounds(p)).toEqual([[-105, 35], [-87, 42]])
    expect(planBounds(makePlan({ routes: [] }))).toBeNull()
  })
})
