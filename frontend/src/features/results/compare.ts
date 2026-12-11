import type { Route, TripPlan } from '../../api/types'
import { formatDuration } from '../../lib/datetime'

/**
 * The backend's ranking order (routing/domain/ranking.py), mirrored so the UI
 * can explain a recommendation. Values are rounded the same way (0.1 mi, 0.01
 * score, whole minutes), so a tie here is a tie there.
 */
export type CriterionKey = 'no_travel' | 'severe' | 'high' | 'avg_risk' | 'time'

export interface Criterion {
  key: CriterionKey
  label: string
  value: (r: Route) => number
  format: (v: number) => string
}

const r1 = (x: number) => Math.round(x * 10) / 10
const mi = (v: number) => `${v.toLocaleString('en-US', { maximumFractionDigits: 1 })} mi`

export const CRITERIA: readonly Criterion[] = [
  { key: 'no_travel', label: 'No Travel miles', value: (r) => r1(r.summary.miles_by_level.no_travel ?? 0), format: mi },
  { key: 'severe', label: 'Severe miles', value: (r) => r1(r.summary.miles_by_level.severe ?? 0), format: mi },
  { key: 'high', label: 'High miles', value: (r) => r1(r.summary.miles_by_level.high ?? 0), format: mi },
  {
    key: 'avg_risk',
    label: 'Average risk',
    value: (r) => Math.round((r.summary.avg_risk ?? 0) * 100) / 100,
    format: (v) => `${v.toFixed(2)} / 4`,
  },
  { key: 'time', label: 'Drive time', value: (r) => Math.round(r.duration_s / 60), format: (v) => formatDuration(v * 60) },
]

const WIN_TEXT: Record<CriterionKey, string> = {
  no_travel: 'avoids No Travel weather',
  severe: 'has the fewest Severe miles',
  high: 'has the fewest High miles',
  avg_risk: 'has the lowest average risk',
  time: 'is the fastest',
}

export interface Explanation {
  winner: Route | null
  runnerUp: Route | null
  deciding: CriterionKey | null
  sentence: string
}

export function explainRecommendation(plan: TripPlan): Explanation {
  const ranked = [...plan.routes].sort((a, b) => a.rank - b.rank)
  const winner = plan.routes.find((r) => r.id === plan.recommended_route_id) ?? null
  if (!winner) {
    return {
      winner: null,
      runnerUp: null,
      deciding: null,
      sentence: ranked.length
        ? 'No route is recommended: every route crosses No Travel weather at this departure time.'
        : 'No routes were found.',
    }
  }
  const runnerUp = ranked.find((r) => r.id !== winner.id) ?? null
  if (!runnerUp) {
    return { winner, runnerUp, deciding: null, sentence: `Route ${winner.rank} is the only distinct truck route found.` }
  }
  const ties: Criterion[] = []
  for (const c of CRITERIA) {
    const a = c.value(winner)
    const b = c.value(runnerUp)
    if (a === b) {
      ties.push(c)
      continue
    }
    const vs =
      c.key === 'time'
        ? `${formatDuration(Math.abs(b - a) * 60)} faster than route ${runnerUp.rank}`
        : `${c.format(a)} vs ${c.format(b)} on route ${runnerUp.rank}`
    const tied = ties.filter((t) => t.key !== 'no_travel' || t.value(winner) > 0)
    const tieText = tied.length ? ` Both tie on ${tied.map((t) => t.label.toLowerCase()).join(', ')}.` : ''
    return { winner, runnerUp, deciding: c.key, sentence: `Route ${winner.rank} ${WIN_TEXT[c.key]}: ${vs}.${tieText}` }
  }
  return { winner, runnerUp, deciding: null, sentence: `Routes ${winner.rank} and ${runnerUp.rank} score the same; route ${winner.rank} is listed first.` }
}

/** The best (lowest) value of each criterion across routes. */
export function bestValues(routes: Route[]): Record<CriterionKey, number> {
  const out = {} as Record<CriterionKey, number>
  for (const c of CRITERIA) out[c.key] = Math.min(...routes.map(c.value))
  return out
}
