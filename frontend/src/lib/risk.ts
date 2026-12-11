import type { RiskLevel } from '../api/types'

/** Display order and labels; colors are CSS variables (--risk-*) so the map can reuse them. */
export const RISK_LEVELS: readonly RiskLevel[] = ['low', 'moderate', 'high', 'severe', 'no_travel', 'unknown']

export const RISK_LABEL: Record<RiskLevel, string> = {
  low: 'Low',
  moderate: 'Moderate',
  high: 'High',
  severe: 'Severe',
  no_travel: 'No Travel',
  unknown: 'No forecast',
}

export const riskVar = (level: RiskLevel) => `var(--risk-${level.replace('_', '-')})`
