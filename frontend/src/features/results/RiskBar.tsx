import type { RiskLevel } from '../../api/types'
import { RISK_LABEL, RISK_LEVELS, riskVar } from '../../lib/risk'

/** Stacked bar of miles per risk level along a route. */
export function RiskBar({ milesByLevel, total }: { milesByLevel: Record<RiskLevel, number>; total: number }) {
  const parts = RISK_LEVELS.filter((l) => (milesByLevel[l] ?? 0) > 0)
  const description = parts.map((l) => `${RISK_LABEL[l]} ${Math.round(milesByLevel[l])} mi`).join(', ')
  return (
    <div className="risk-bar" role="img" aria-label={`Risk along route: ${description}`}>
      {parts.map((l) => (
        <span
          key={l}
          className="risk-bar__seg"
          style={{ flexGrow: milesByLevel[l] / Math.max(total, 1), background: riskVar(l) }}
          title={`${RISK_LABEL[l]}: ${Math.round(milesByLevel[l])} mi`}
        />
      ))}
    </div>
  )
}

export function RiskBadge({ level }: { level: RiskLevel }) {
  return (
    <span className={`risk-badge risk-badge--${level}`}>
      <span className="risk-badge__dot" style={{ background: riskVar(level) }} aria-hidden="true" />
      {RISK_LABEL[level]}
    </span>
  )
}
