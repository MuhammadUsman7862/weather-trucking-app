import type { Route } from '../../api/types'
import { formatDuration, formatWallClock } from '../../lib/datetime'
import { RiskBadge, RiskBar } from './RiskBar'

interface Props {
  route: Route
  selected: boolean
  onSelect: () => void
}

export function RouteCard({ route, selected, onSelect }: Props) {
  const m = route.summary.miles_by_level
  const hazardMiles = (m.high ?? 0) + (m.severe ?? 0) + (m.no_travel ?? 0)
  return (
    <li>
      <button
        type="button"
        className={`route-card${selected ? ' is-selected' : ''}${route.summary.has_no_travel ? ' is-blocked' : ''}`}
        aria-pressed={selected}
        onClick={onSelect}
      >
        <div className="route-card__head">
          <span className="route-card__rank" aria-label={`Rank ${route.rank}`}>
            {route.rank}
          </span>
          <span className="route-card__label">{route.label || `Route ${route.id}`}</span>
          {route.recommended && <span className="tag tag--go">Recommended</span>}
          {route.summary.has_no_travel && <span className="tag tag--stop">No Travel</span>}
        </div>

        <dl className="route-card__stats">
          <div>
            <dt>Distance</dt>
            <dd>{Math.round(route.distance_mi).toLocaleString('en-US')} mi</dd>
          </div>
          <div>
            <dt>Drive time</dt>
            <dd>
              {formatDuration(route.duration_s)}
              {route.time_vs_fastest_s > 60 && (
                <small className="muted route-card__delta">+{formatDuration(route.time_vs_fastest_s)} vs fastest</small>
              )}
            </dd>
          </div>
          <div>
            <dt>Arrive</dt>
            <dd>{formatWallClock(route.arrival_local, { withDate: true })}</dd>
          </div>
        </dl>

        <RiskBar milesByLevel={m} total={route.distance_mi} />
        <div className="route-card__foot">
          <span>
            Worst: <RiskBadge level={route.summary.worst_level} />
          </span>
          <span className="muted">
            {hazardMiles > 0 ? `${Math.round(hazardMiles)} mi High or worse` : 'No High-risk miles'}
          </span>
        </div>
        {route.decided_by && <p className="route-card__why muted">Ranked by {route.decided_by}</p>}
      </button>
    </li>
  )
}
