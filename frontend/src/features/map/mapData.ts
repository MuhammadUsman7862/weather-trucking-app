import type { Feature, FeatureCollection, LineString, Point, Polygon } from 'geojson'
import type { Route, RiskLevel, TripPlan } from '../../api/types'
import { decodeRoute, interpolate, measure, pointAt, slice, type LngLat, type MeasuredLine } from '../../lib/geo'
import type { Heatmap } from './useHeatmap'

/** A route's decoded line plus a factor mapping the API's mileage onto the line's own measured length. */
export interface RouteGeometry {
  id: string
  line: MeasuredLine
  scale: number
}

export function buildGeometries(plan: TripPlan): RouteGeometry[] {
  return plan.routes.map((r) => {
    let coords = decodeRoute(r.polyline)
    if (coords.length < 2) coords = r.checkpoints.map((c) => [c.lng, c.lat] as LngLat) // fallback: connect checkpoints
    const line = measure(coords)
    return { id: r.id, line, scale: r.distance_mi > 0 ? line.length / r.distance_mi : 1 }
  })
}

export interface RouteProps {
  id: string
  rank: number
  recommended: boolean
  selected: boolean
}

export function routeLines(plan: TripPlan, geoms: RouteGeometry[], selectedId: string | null): FeatureCollection<LineString, RouteProps> {
  return {
    type: 'FeatureCollection',
    features: plan.routes.map((r, i) => ({
      type: 'Feature',
      properties: { id: r.id, rank: r.rank, recommended: r.recommended, selected: r.id === selectedId },
      geometry: { type: 'LineString', coordinates: geoms[i].line.coords },
    })),
  }
}

/**
 * The selected route cut into stretches coloured by checkpoint risk. Each
 * checkpoint covers the miles from the midpoint with its previous neighbour to
 * the midpoint with its next one, as the backend counts them.
 */
export function riskSegments(route: Route, geom: RouteGeometry): FeatureCollection<LineString, { level: RiskLevel }> {
  const cps = route.checkpoints
  const features: Feature<LineString, { level: RiskLevel }>[] = []
  for (let i = 0; i < cps.length; i++) {
    const from = i === 0 ? 0 : (cps[i - 1].distance_mi + cps[i].distance_mi) / 2
    const to = i === cps.length - 1 ? route.distance_mi : (cps[i].distance_mi + cps[i + 1].distance_mi) / 2
    const coords = slice(geom.line, from * geom.scale, to * geom.scale)
    if (coords.length >= 2) {
      features.push({ type: 'Feature', properties: { level: cps[i].risk.level }, geometry: { type: 'LineString', coordinates: coords } })
    }
  }
  return { type: 'FeatureCollection', features: mergeRuns(features) }
}

/** Joins neighbouring stretches of the same level, so the line draws without seams. */
function mergeRuns(fs: Feature<LineString, { level: RiskLevel }>[]) {
  const out: typeof fs = []
  for (const f of fs) {
    const last = out[out.length - 1]
    if (last && last.properties.level === f.properties.level) {
      last.geometry.coordinates.push(...f.geometry.coordinates.slice(1))
    } else {
      out.push({ ...f, geometry: { type: 'LineString', coordinates: [...f.geometry.coordinates] } })
    }
  }
  return out
}

export interface CheckpointProps {
  routeId: string
  index: number
  level: RiskLevel
  kind: string
}

export function checkpointPoints(route: Route): FeatureCollection<Point, CheckpointProps> {
  return {
    type: 'FeatureCollection',
    features: route.checkpoints.map((c) => ({
      type: 'Feature',
      id: c.index,
      properties: { routeId: route.id, index: c.index, level: c.risk.level, kind: c.kind },
      geometry: { type: 'Point', coordinates: [c.lng, c.lat] },
    })),
  }
}

/** One square cell per corridor grid point; feature id = point index, used for feature-state. */
export function heatCells(h: Heatmap): FeatureCollection<Polygon> {
  const half = h.grid.cell_deg / 2
  const n = Math.min(h.grid.corridor_points, h.points.lat.length)
  const features: Feature<Polygon>[] = new Array(n)
  for (let i = 0; i < n; i++) {
    const lat = h.points.lat[i]
    const lng = h.points.lng[i]
    features[i] = {
      type: 'Feature',
      id: i,
      properties: {},
      geometry: {
        type: 'Polygon',
        coordinates: [[[lng - half, lat - half], [lng + half, lat - half], [lng + half, lat + half], [lng - half, lat + half], [lng - half, lat - half]]],
      },
    }
  }
  return { type: 'FeatureCollection', features }
}

/** Hours after `startUtc` at which the truck reaches each checkpoint. */
export function checkpointHours(route: Route, startUtc: string): number[] {
  const t0 = Date.parse(startUtc)
  return route.checkpoints.map((c) => (Date.parse(c.eta_utc) - t0) / 3_600_000)
}

export type TruckStatus = 'waiting' | 'driving' | 'arrived'

/** Where the truck is `hour` hours after the heatmap start (linear between checkpoint ETAs). */
export function truckAt(route: Route, geom: RouteGeometry, hours: number[], hour: number): { at: LngLat; mile: number; status: TruckStatus } {
  const miles = route.checkpoints.map((c) => c.distance_mi)
  const mile = interpolate(hours, miles, hour)
  const status: TruckStatus = hour < (hours[0] ?? 0) ? 'waiting' : hour >= (hours[hours.length - 1] ?? 0) ? 'arrived' : 'driving'
  return { at: pointAt(geom.line, mile * geom.scale), mile, status }
}

/** [[west, south], [east, north]] covering every route. */
export function planBounds(plan: TripPlan): [[number, number], [number, number]] | null {
  if (!plan.routes.length) return null
  let w = Infinity, s = Infinity, e = -Infinity, n = -Infinity
  for (const r of plan.routes) {
    const [a, b, c, d] = r.bbox
    w = Math.min(w, a); s = Math.min(s, b); e = Math.max(e, c); n = Math.max(n, d)
  }
  return Number.isFinite(w) ? [[w, s], [e, n]] : null
}

/** The point halfway along a route, for its rank badge. */
export function midpoint(geom: RouteGeometry, offset = 0.5): LngLat {
  return pointAt(geom.line, geom.line.length * offset)
}
