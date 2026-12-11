import { describe, expect, it } from 'vitest'
import { HEAT_SCALES, HEAT_VARIABLES, heatFillColor } from './layers'

describe('heat scales', () => {
  it.each(HEAT_VARIABLES)('%s has one more stop than edges, ascending edges', (v) => {
    const s = HEAT_SCALES[v]
    expect(s.stops.length).toBe(s.edges.length + 1)
    expect([...s.edges].sort((a, b) => a - b)).toEqual(s.edges)
  })

  it('puts the brief thresholds on band edges', () => {
    expect(HEAT_SCALES.wind_mph.edges).toEqual([25, 35, 45, 55])
    expect(HEAT_SCALES.rain_in_hr_x100.edges.at(-1)).toBe(101) // No Travel is strictly above 1.00 in/hr
    expect(HEAT_SCALES.snow_in_hr_x100.edges.at(-1)).toBe(301) // and above 3.0 in/hr
  })

  it('reads the value from feature-state and hides missing cells', () => {
    const expr = JSON.stringify(heatFillColor('risk'))
    expect(expr).toContain('"feature-state","v"')
    expect(expr).toContain('rgba(0,0,0,0)')
  })
})
