import { decode } from '@here/flexpolyline'

/** [lng, lat], GeoJSON order. */
export type LngLat = [number, number]

const EARTH_RADIUS_MI = 3958.8
const RAD = Math.PI / 180

export function haversineMi(a: LngLat, b: LngLat): number {
  const dLat = (b[1] - a[1]) * RAD
  const dLng = (b[0] - a[0]) * RAD
  const s = Math.sin(dLat / 2) ** 2 + Math.cos(a[1] * RAD) * Math.cos(b[1] * RAD) * Math.sin(dLng / 2) ** 2
  return 2 * EARTH_RADIUS_MI * Math.asin(Math.min(1, Math.sqrt(s)))
}

/** Decodes a HERE flexible polyline into [lng, lat] pairs. Returns [] if it is not decodable. */
export function decodeRoute(polyline: string): LngLat[] {
  try {
    return decode(polyline).polyline.map((p) => [p[1], p[0]] as LngLat)
  } catch {
    return []
  }
}

/** A line with cumulative distance (mi) at each vertex, for slicing and locating by mileage. */
export interface MeasuredLine {
  coords: LngLat[]
  cum: Float64Array
  length: number
}

export function measure(coords: LngLat[]): MeasuredLine {
  const cum = new Float64Array(coords.length)
  for (let i = 1; i < coords.length; i++) cum[i] = cum[i - 1] + haversineMi(coords[i - 1], coords[i])
  return { coords, cum, length: coords.length ? cum[coords.length - 1] : 0 }
}

/** Index of the last vertex at or before distance d (binary search). */
function vertexBefore(line: MeasuredLine, d: number): number {
  let lo = 0
  let hi = line.coords.length - 1
  while (lo < hi) {
    const mid = (lo + hi + 1) >> 1
    if (line.cum[mid] <= d) lo = mid
    else hi = mid - 1
  }
  return lo
}

function lerp(a: LngLat, b: LngLat, t: number): LngLat {
  return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t]
}

/** The point at distance d along the line (clamped to its ends). */
export function pointAt(line: MeasuredLine, d: number): LngLat {
  const n = line.coords.length
  if (n === 0) return [0, 0]
  if (d <= 0 || n === 1) return line.coords[0]
  if (d >= line.length) return line.coords[n - 1]
  const i = vertexBefore(line, d)
  const seg = line.cum[i + 1] - line.cum[i]
  return lerp(line.coords[i], line.coords[i + 1], seg > 0 ? (d - line.cum[i]) / seg : 0)
}

/** The part of the line between distances `from` and `to`. */
export function slice(line: MeasuredLine, from: number, to: number): LngLat[] {
  if (line.coords.length < 2 || to <= from) return []
  const a = Math.max(0, from)
  const b = Math.min(line.length, to)
  const out: LngLat[] = [pointAt(line, a)]
  const i0 = vertexBefore(line, a) + 1
  for (let i = i0; i < line.coords.length && line.cum[i] < b; i++) out.push(line.coords[i])
  out.push(pointAt(line, b))
  return out
}

/** Piecewise-linear interpolation: the y at x over sorted xs. Clamps to the ends. */
export function interpolate(xs: ArrayLike<number>, ys: ArrayLike<number>, x: number): number {
  const n = xs.length
  if (n === 0) return 0
  if (x <= xs[0]) return ys[0]
  if (x >= xs[n - 1]) return ys[n - 1]
  let lo = 0
  let hi = n - 1
  while (hi - lo > 1) {
    const mid = (lo + hi) >> 1
    if (xs[mid] <= x) lo = mid
    else hi = mid
  }
  const span = xs[hi] - xs[lo]
  return span > 0 ? ys[lo] + ((ys[hi] - ys[lo]) * (x - xs[lo])) / span : ys[lo]
}
