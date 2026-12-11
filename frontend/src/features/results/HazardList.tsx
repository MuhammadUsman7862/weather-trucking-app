import type { Route } from '../../api/types'
import { formatWallClock } from '../../lib/datetime'
import { RiskBadge } from './RiskBar'

const HAZARD = new Set(['high', 'severe', 'no_travel', 'unknown'])

/** The checkpoints a driver needs to know about: High or worse, plus gaps in the forecast. */
export function HazardList({ route }: { route: Route }) {
  const hazards = route.checkpoints.filter((c) => HAZARD.has(c.risk.level))
  if (hazards.length === 0) {
    return <p className="muted hazard-empty">No High, Severe or No Travel checkpoints on this route.</p>
  }
  return (
    <ol className="hazard-list">
      {hazards.map((c) => (
        <li key={c.index} className={`hazard hazard--${c.risk.level}`}>
          <div className="hazard__where">
            <strong>Mile {Math.round(c.distance_mi)}</strong>
            <span className="muted">{formatWallClock(c.eta_local, { withDate: true })}</span>
          </div>
          <RiskBadge level={c.risk.level} />
          {c.weather && (
            <p className="hazard__wx">
              Wind {Math.round(c.weather.wind_mph ?? 0)} mph
              {c.weather.gust_mph != null && `, gusts ${Math.round(c.weather.gust_mph)}`}
              {(c.weather.rain_in_hr ?? 0) > 0 && ` · Rain ${c.weather.rain_in_hr} in/hr`}
              {(c.weather.snow_in_hr ?? 0) > 0 && ` · Snow ${c.weather.snow_in_hr} in/hr`}
            </p>
          )}
          {c.risk.reasons.length > 0 && (
            <ul className="hazard__reasons">
              {c.risk.reasons.map((r) => (
                <li key={r}>{r}</li>
              ))}
            </ul>
          )}
        </li>
      ))}
    </ol>
  )
}
