import type { TripPlan } from '../../api/types'
import { bestValues, CRITERIA, explainRecommendation } from './compare'

interface Props {
  plan: TripPlan
  selectedRouteId: string | null
  onSelectRoute: (id: string) => void
}

/** Side-by-side ranking metrics, best value per row marked, and the row that decided the recommendation highlighted. */
export function RouteComparison({ plan, selectedRouteId, onSelectRoute }: Props) {
  const routes = [...plan.routes].sort((a, b) => a.rank - b.rank)
  const why = explainRecommendation(plan)
  const best = bestValues(routes)
  const rows = CRITERIA.filter((c) => c.key !== 'no_travel' || routes.some((r) => c.value(r) > 0))

  return (
    <div className="compare">
      <div className={`why${why.winner ? '' : ' why--none'}`} role="note">
        <p className="why__title">{why.winner ? `Why route ${why.winner.rank} is recommended` : 'No recommendation'}</p>
        <p>{why.sentence}</p>
        <p className="why__order muted">Ranked by Severe miles, then High miles, average risk, and drive time.</p>
      </div>

      {routes.length > 1 && (
        <div className="compare__scroll">
          <table className="compare__table">
            <caption className="visually-hidden">Route comparison by ranking criteria</caption>
            <thead>
              <tr>
                <th scope="col">
                  <span className="visually-hidden">Criterion</span>
                </th>
                {routes.map((r) => (
                  <th key={r.id} scope="col" className={r.id === selectedRouteId ? 'is-selected' : undefined}>
                    <button type="button" className="compare__route" onClick={() => onSelectRoute(r.id)} aria-pressed={r.id === selectedRouteId}>
                      <span className="route-card__rank">{r.rank}</span>
                      {r.recommended && <span className="visually-hidden"> recommended</span>}
                    </button>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((c) => (
                <tr key={c.key} className={c.key === why.deciding ? 'is-deciding' : undefined}>
                  <th scope="row">
                    {c.label}
                    {c.key === why.deciding && <span className="compare__decider"> decided</span>}
                  </th>
                  {routes.map((r) => {
                    const v = c.value(r)
                    const isBest = v === best[c.key]
                    return (
                      <td key={r.id} className={`${isBest ? 'is-best' : ''}${r.id === selectedRouteId ? ' is-selected' : ''}`}>
                        {c.format(v)}
                        {isBest && <span className="visually-hidden"> (best)</span>}
                      </td>
                    )
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
