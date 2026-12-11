import { describe, expect, it } from 'vitest'
import { makePlan, makeRoute } from '../../test/fixtures'
import { bestValues, explainRecommendation } from './compare'

const levels = (o: Partial<Record<string, number>>) => ({ low: 0, moderate: 0, high: 0, severe: 0, no_travel: 0, unknown: 0, ...o })
function route(id: string, rank: number, miles: Partial<Record<string, number>>, avg: number, minutes: number) {
  const r = makeRoute({ id, rank, recommended: rank === 1, duration_s: minutes * 60 })
  r.summary = { ...r.summary, miles_by_level: levels(miles), avg_risk: avg, has_no_travel: (miles.no_travel ?? 0) > 0 }
  return r
}

describe('explainRecommendation', () => {
  it('names the first criterion that differs, and the ties above it', () => {
    const plan = makePlan({ recommended_route_id: 'a', routes: [route('a', 1, { high: 0 }, 0, 600), route('b', 2, { high: 50 }, 0.8, 500)] })
    const e = explainRecommendation(plan)
    expect(e.deciding).toBe('high')
    expect(e.sentence).toBe('Route 1 has the fewest High miles: 0 mi vs 50 mi on route 2. Both tie on severe miles.')
  })

  it('explains a win on Severe miles before High miles', () => {
    const plan = makePlan({ recommended_route_id: 'a', routes: [route('a', 1, { severe: 10, high: 300 }, 1.5, 600), route('b', 2, { severe: 20 }, 0.5, 500)] })
    expect(explainRecommendation(plan).deciding).toBe('severe')
  })

  it('explains a time win in plain words', () => {
    const plan = makePlan({ recommended_route_id: 'a', routes: [route('a', 1, {}, 0, 600), route('b', 2, {}, 0, 625)] })
    const e = explainRecommendation(plan)
    expect(e.deciding).toBe('time')
    expect(e.sentence).toContain('25 min faster than route 2')
  })

  it('treats values within rounding as a tie, like the backend', () => {
    const plan = makePlan({ recommended_route_id: 'a', routes: [route('a', 1, { high: 10.01 }, 0.501, 600), route('b', 2, { high: 10.04 }, 0.504, 600.2)] })
    expect(explainRecommendation(plan).deciding).toBeNull()
  })

  it('says when nothing is recommended or only one route exists', () => {
    const blocked = makePlan({ recommended_route_id: null, safe_route_available: false, routes: [route('a', 1, { no_travel: 5 }, 3, 600)] })
    expect(explainRecommendation(blocked).sentence).toMatch(/No route is recommended/)
    const one = makePlan({ recommended_route_id: 'a', routes: [route('a', 1, {}, 0, 600)] })
    expect(explainRecommendation(one).sentence).toMatch(/only distinct truck route/)
  })

  it('finds the best value of each criterion', () => {
    const b = bestValues([route('a', 1, { high: 5 }, 0.2, 600), route('b', 2, { high: 1 }, 0.4, 550)])
    expect(b).toMatchObject({ high: 1, avg_risk: 0.2, time: 550 })
  })
})
