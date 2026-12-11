import { encode } from '@here/flexpolyline'
import { describe, expect, it } from 'vitest'
import { decodeRoute, haversineMi, interpolate, measure, pointAt, slice, type LngLat } from './geo'

describe('geo', () => {
  it('measures great-circle miles', () => {
    // Denver to Chicago is about 920 mi as the crow flies.
    expect(haversineMi([-104.99, 39.74], [-87.63, 41.88])).toBeGreaterThan(900)
    expect(haversineMi([-104.99, 39.74], [-87.63, 41.88])).toBeLessThan(935)
  })

  it('decodes HERE flexible polylines into [lng, lat] and tolerates garbage', () => {
    const s = encode({ precision: 5, thirdDim: 0, thirdDimPrecision: 0, polyline: [[39.7, -105.0], [41.9, -87.6]] })
    expect(decodeRoute(s)).toEqual([[-105, 39.7], [-87.6, 41.9]])
    expect(decodeRoute('not a polyline!')).toEqual([])
  })

  const line = measure([[0, 0], [0, 1], [0, 2]] as LngLat[])

  it('locates points by distance, clamped to the ends', () => {
    expect(line.length).toBeCloseTo(2 * 69.09, 0)
    expect(pointAt(line, line.length / 4)[1]).toBeCloseTo(0.5, 5)
    expect(pointAt(line, -5)).toEqual([0, 0])
    expect(pointAt(line, 1e9)).toEqual([0, 2])
  })

  it('slices a stretch, keeping inner vertices', () => {
    const half = line.length / 2
    const s = slice(line, half / 2, half * 1.5)
    expect(s[0][1]).toBeCloseTo(0.5, 5)
    expect(s[1]).toEqual([0, 1])
    expect(s[s.length - 1][1]).toBeCloseTo(1.5, 5)
    expect(slice(line, 10, 5)).toEqual([])
  })

  it('interpolates piecewise-linearly with clamping', () => {
    expect(interpolate([0, 10], [0, 100], 2.5)).toBe(25)
    expect(interpolate([0, 10], [0, 100], -1)).toBe(0)
    expect(interpolate([0, 10], [0, 100], 99)).toBe(100)
    expect(interpolate([0, 5, 5, 10], [0, 50, 60, 100], 5)).toBeGreaterThanOrEqual(50)
    expect(interpolate([], [], 3)).toBe(0)
  })
})
