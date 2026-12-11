import type { Checkpoint } from '../../api/types'
import { formatWallClock } from '../../lib/datetime'
import { RISK_LABEL } from '../../lib/risk'
import { RISK_COLORS } from './layers'

/** Builds popup content with DOM APIs (never innerHTML), since labels come from outside services. */
function el<K extends keyof HTMLElementTagNameMap>(tag: K, className?: string, text?: string): HTMLElementTagNameMap[K] {
  const e = document.createElement(tag)
  if (className) e.className = className
  if (text !== undefined) e.textContent = text
  return e
}

export function checkpointPopup(c: Checkpoint, routeRank: number): HTMLElement {
  const root = el('div', 'map-popup')
  const kind = c.kind === 'origin' ? 'Origin' : c.kind === 'destination' ? 'Destination' : `Checkpoint ${c.index}`
  root.append(el('p', 'map-popup__title', `${kind} · mile ${Math.round(c.distance_mi)}`))
  root.append(el('p', 'map-popup__meta', `Route ${routeRank} · ETA ${formatWallClock(c.eta_local, { withDate: true })}`))

  const badge = el('p', 'map-popup__risk')
  const dot = el('span', 'map-popup__dot')
  dot.style.background = RISK_COLORS[c.risk.level]
  badge.append(dot, document.createTextNode(RISK_LABEL[c.risk.level]))
  root.append(badge)

  if (c.weather) {
    const w = c.weather
    const parts = [`Wind ${fmt(w.wind_mph, 0)} mph`]
    if (w.gust_mph != null) parts.push(`gusts ${fmt(w.gust_mph, 0)}`)
    parts.push(`rain ${fmt(w.rain_in_hr, 2)} in/hr`, `snow ${fmt(w.snow_in_hr, 2)} in/hr`)
    root.append(el('p', 'map-popup__wx', parts.join(' · ')))
  } else {
    root.append(el('p', 'map-popup__wx', 'No forecast for this time and place.'))
  }
  if (c.risk.reasons.length) {
    const ul = el('ul', 'map-popup__reasons')
    for (const r of c.risk.reasons) ul.append(el('li', undefined, r))
    root.append(ul)
  }
  return root
}

export function cellPopup(label: string, value: string, time: string): HTMLElement {
  const root = el('div', 'map-popup')
  root.append(el('p', 'map-popup__title', `${label}: ${value}`))
  root.append(el('p', 'map-popup__meta', time))
  return root
}

function fmt(v: number | null, digits: number): string {
  return v == null ? '–' : v.toFixed(digits)
}
