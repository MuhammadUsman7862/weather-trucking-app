import { memo } from 'react'
import { HEAT_SCALES, HEAT_VARIABLES, RISK_COLORS, type HeatVariable } from './layers'

interface Props {
  variable: HeatVariable
  onVariableChange: (v: HeatVariable) => void
  showHeatmap: boolean
  onShowHeatmapChange: (v: boolean) => void
  simulated: boolean
}

// Open on desktop; collapsed on phones, where it would cover most of the map.
const WIDE_SCREEN = typeof window === 'undefined' || !window.matchMedia || window.matchMedia('(min-width: 901px)').matches

export const Legend = memo(function Legend({ variable, onVariableChange, showHeatmap, onShowHeatmapChange, simulated }: Props) {
  const scale = HEAT_SCALES[variable]
  return (
    <div className="map-legend">
      <div className="map-legend__head">
        <label className="toggle">
          <input type="checkbox" checked={showHeatmap} onChange={(e) => onShowHeatmapChange(e.target.checked)} />
          <span>Corridor weather</span>
        </label>
        {simulated && <span className="map-legend__sim">Simulated</span>}
      </div>
      <div className="chip-group" role="radiogroup" aria-label="Weather layer">
        {HEAT_VARIABLES.map((v) => (
          <label key={v} className={`chip${v === variable ? ' is-selected' : ''}`}>
            <input type="radio" name="heat-variable" value={v} checked={v === variable} onChange={() => onVariableChange(v)} disabled={!showHeatmap} />
            {HEAT_SCALES[v].short}
          </label>
        ))}
      </div>
      <details className="map-legend__details" open={WIDE_SCREEN}>
        <summary>Legend</summary>
      <p className="map-legend__title">{scale.label}</p>
      <ul className="map-legend__scale">
        {scale.stops.map((s) => (
          <li key={s.label}>
            <span className="swatch" style={{ background: s.color }} data-clear={s.color.startsWith('rgba') || undefined} />
            {s.label}
          </li>
        ))}
      </ul>
      <p className="map-legend__title">Route risk at ETA</p>
      <ul className="map-legend__scale">
        {(['low', 'moderate', 'high', 'severe', 'no_travel'] as const).map((l) => (
          <li key={l}>
            <span className="swatch swatch--line" style={{ background: RISK_COLORS[l] }} />
            {l === 'no_travel' ? 'No Travel' : l[0].toUpperCase() + l.slice(1)}
          </li>
        ))}
      </ul>
      </details>
    </div>
  )
})
