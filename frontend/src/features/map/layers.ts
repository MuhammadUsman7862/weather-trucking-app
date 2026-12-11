import type { ExpressionSpecification } from 'maplibre-gl'
import type { RiskLevel } from '../../api/types'

/** Heatmap variables the backend serves; values are small integers, -1 = no forecast. */
export type HeatVariable = 'risk' | 'wind_mph' | 'rain_in_hr_x100' | 'snow_in_hr_x100'
export const HEAT_VARIABLES: readonly HeatVariable[] = ['risk', 'wind_mph', 'rain_in_hr_x100', 'snow_in_hr_x100']

/** Hex values matching the --risk-* CSS variables (MapLibre cannot read CSS variables). */
export const RISK_COLORS: Record<RiskLevel, string> = {
  low: '#2e9e5b',
  moderate: '#e0b300',
  high: '#f07b12',
  severe: '#d42a20',
  no_travel: '#6b1d8f',
  unknown: '#9aa4b2',
}
const RISK_BY_CODE: RiskLevel[] = ['low', 'moderate', 'high', 'severe', 'no_travel']

export interface LegendStop {
  color: string
  label: string
}

export interface HeatScale {
  label: string
  short: string
  /** Lower edges (in the encoded integer unit) of each stop after the first. */
  edges: number[]
  stops: LegendStop[]
  /** Formats an encoded value for a tooltip. */
  format: (v: number) => string
}

const CLEAR = 'rgba(0,0,0,0)'
// Sequential palettes; the first stop of precipitation is transparent so dry cells show the basemap.
const WIND = ['#dbeafe', '#93c5fd', '#3b82f6', '#1d4ed8', '#7c3aed']
const RAIN = [CLEAR, '#a7f3d0', '#34d399', '#0d9488', '#1e3a8a', '#6b1d8f']
const SNOW = [CLEAR, '#e0e7ff', '#a5b4fc', '#6366f1', '#4338ca', '#6b1d8f']

/**
 * Bands follow the brief's thresholds, so the colours line up with the risk
 * rules: wind [25, 35, 45, 55) mph; rain 0.10/0.25/0.50 in/hr, No Travel above
 * 1.00; snow 0.5/1/2 in/hr, No Travel above 3.0. Values are hundredths of an inch.
 */
export const HEAT_SCALES: Record<HeatVariable, HeatScale> = {
  risk: {
    label: 'Risk for this load',
    short: 'Risk',
    edges: [1, 2, 3, 4],
    stops: RISK_BY_CODE.map((l) => ({ color: RISK_COLORS[l], label: l === 'no_travel' ? 'No Travel' : l[0].toUpperCase() + l.slice(1) })),
    format: (v) => (RISK_BY_CODE[v] ?? 'unknown').replace('_', ' '),
  },
  wind_mph: {
    label: 'Sustained wind (mph)',
    short: 'Wind',
    edges: [25, 35, 45, 55],
    stops: [
      { color: WIND[0], label: '< 25' },
      { color: WIND[1], label: '25–34' },
      { color: WIND[2], label: '35–44' },
      { color: WIND[3], label: '45–54' },
      { color: WIND[4], label: '55+' },
    ],
    format: (v) => `${v} mph`,
  },
  rain_in_hr_x100: {
    label: 'Rain (in/hr)',
    short: 'Rain',
    edges: [1, 10, 25, 50, 101],
    stops: [
      { color: RAIN[0], label: 'Dry' },
      { color: RAIN[1], label: '< 0.10' },
      { color: RAIN[2], label: '0.10–0.24' },
      { color: RAIN[3], label: '0.25–0.49' },
      { color: RAIN[4], label: '0.50–1.00' },
      { color: RAIN[5], label: '> 1.00' },
    ],
    format: (v) => `${(v / 100).toFixed(2)} in/hr`,
  },
  snow_in_hr_x100: {
    label: 'Snow (in/hr)',
    short: 'Snow',
    edges: [1, 50, 100, 200, 301],
    stops: [
      { color: SNOW[0], label: 'None' },
      { color: SNOW[1], label: '< 0.5' },
      { color: SNOW[2], label: '0.5–0.9' },
      { color: SNOW[3], label: '1.0–1.9' },
      { color: SNOW[4], label: '2.0–3.0' },
      { color: SNOW[5], label: '> 3.0' },
    ],
    format: (v) => `${(v / 100).toFixed(2)} in/hr`,
  },
}

/** fill-color for the heatmap cells, driven by feature-state `v` so scrubbing never touches source data. */
export function heatFillColor(variable: HeatVariable): ExpressionSpecification {
  const s = HEAT_SCALES[variable]
  const step: unknown[] = ['step', ['feature-state', 'v'], s.stops[0].color]
  s.edges.forEach((edge, i) => step.push(edge, s.stops[i + 1].color))
  return ['case', ['<', ['coalesce', ['feature-state', 'v'], -1], 0], CLEAR, step] as unknown as ExpressionSpecification
}

export const riskColorExpression: ExpressionSpecification = [
  'match',
  ['get', 'level'],
  ...(Object.entries(RISK_COLORS).flat() as string[]),
  RISK_COLORS.unknown,
] as unknown as ExpressionSpecification
