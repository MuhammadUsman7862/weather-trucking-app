import { lazy, Suspense, useCallback, useMemo, useState } from 'react'
import type { TripPlan } from '../../api/types'
import { describeError } from '../../api/errors'
import { Spinner } from '../../components/Spinner'
import { formatDuration } from '../../lib/datetime'
import type { HeatVariable } from './layers'
import { Legend } from './Legend'
import { buildGeometries, checkpointHours } from './mapData'
import { TimeSlider } from './TimeSlider'
import { useHeatmap } from './useHeatmap'

// MapLibre is large: load it only once there is a plan to show, keeping the form fast to open.
const MapView = lazy(() => import('./MapView'))

interface Props {
  plan: TripPlan | null
  selectedRouteId: string | null
  onSelectRoute: (id: string) => void
}

export function MapPanel({ plan, selectedRouteId, onSelectRoute }: Props) {
  if (!plan) {
    return (
      <section className="map-panel" aria-label="Map">
        <div className="map-panel__placeholder">
          <svg viewBox="0 0 24 24" width="40" height="40" aria-hidden="true">
            <path fill="none" stroke="currentColor" strokeWidth="1.5" d="M9 4 3 6v14l6-2 6 2 6-2V4l-6 2-6-2Zm0 0v14m6-12v14" />
          </svg>
          <p>Plan a trip to see the routes, checkpoints and 48-hour corridor weather here.</p>
        </div>
      </section>
    )
  }
  // Keyed by trip so the hour, layer and playback reset for each new plan.
  return <TripMap key={plan.trip_id} plan={plan} selectedRouteId={selectedRouteId} onSelectRoute={onSelectRoute} />
}

function TripMap({ plan, selectedRouteId, onSelectRoute }: Props & { plan: TripPlan }) {
  const geoms = useMemo(() => buildGeometries(plan), [plan])
  const { state: heat, retry } = useHeatmap(plan.trip_id)
  const heatmap = heat.status === 'ready' ? heat.data : null

  const [hour, setHour] = useState(0)
  const [playing, setPlaying] = useState(false)
  const [variable, setVariable] = useState<HeatVariable>('risk')
  const [showHeatmap, setShowHeatmap] = useState(true)
  const [basemapFallback, setBasemapFallback] = useState(false)

  const maxHour = heatmap ? heatmap.hours - 1 : 48
  const tz = plan.request.timezone
  const formatter = useMemo(() => hourFormatter(tz), [tz])
  const formatHour = useCallback(
    (h: number) => {
      const iso = heatmap?.times_utc[h]
      const t = iso ? Date.parse(iso) : Date.parse(plan.request.departure_utc) + h * 3_600_000
      return formatter.format(t)
    },
    [heatmap, formatter, plan.request.departure_utc],
  )

  const route = plan.routes.find((r) => r.id === selectedRouteId) ?? plan.routes[0]
  const hours = useMemo(() => (heatmap && route ? checkpointHours(route, heatmap.start_utc) : null), [heatmap, route])
  const arrivalHour = hours?.[hours.length - 1]
  const detail = useMemo(() => {
    if (!route || !hours) return undefined
    if (hour < hours[0]) return `Route ${route.rank}: departs in ${formatDuration((hours[0] - hour) * 3600)}`
    if (hour >= hours[hours.length - 1]) return `Route ${route.rank}: arrived`
    let i = 0
    while (i < hours.length - 1 && hours[i + 1] <= hour) i++
    const a = route.checkpoints[i]
    const b = route.checkpoints[i + 1]
    const t = (hour - hours[i]) / Math.max(hours[i + 1] - hours[i], 1e-6)
    const mile = a.distance_mi + (b.distance_mi - a.distance_mi) * t
    return `Route ${route.rank}: truck near mile ${Math.round(mile)} of ${Math.round(route.distance_mi)}`
  }, [route, hours, hour])

  return (
    <section className="map-panel" aria-label="Map">
      <Suspense
        fallback={
          <div className="map-panel__placeholder">
            <Spinner label="Loading map" size={28} />
          </div>
        }
      >
        <MapView
          plan={plan}
          geoms={geoms}
          selectedRouteId={route?.id ?? null}
          onSelectRoute={onSelectRoute}
          heatmap={heatmap}
          variable={variable}
          hour={hour}
          showHeatmap={showHeatmap}
          formatHour={formatHour}
          onBasemapFallback={() => setBasemapFallback(true)}
        />
      </Suspense>

      <div className="map-overlay map-overlay--top">
        <Legend
          variable={variable}
          onVariableChange={setVariable}
          showHeatmap={showHeatmap}
          onShowHeatmapChange={setShowHeatmap}
          simulated={heatmap?.data_source === 'mock'}
        />
        {heat.status === 'loading' && (
          <p className="map-note" role="status">
            <Spinner size={14} /> Loading corridor weather…
          </p>
        )}
        {heat.status === 'error' && (
          <div className="map-note map-note--error" role="alert">
            <span>Corridor weather unavailable: {describeError(heat.error).message}</span>
            <button type="button" className="link-btn" onClick={retry}>
              Try again
            </button>
          </div>
        )}
        {basemapFallback && <p className="map-note">Base map unavailable; showing routes and weather only.</p>}
        {heatmap?.warnings.filter((w) => !plan.warnings.includes(w)).map((w) => (
          <p key={w} className="map-note">
            {w}
          </p>
        ))}
      </div>

      <div className="map-overlay map-overlay--bottom">
        <TimeSlider
          hour={Math.min(hour, maxHour)}
          maxHour={maxHour}
          onChange={setHour}
          playing={playing}
          onPlayingChange={setPlaying}
          label={formatHour(hour)}
          detail={detail}
          arrivalHour={arrivalHour}
          disabled={!heatmap}
        />
      </div>
    </section>
  )
}

/** Formats hours in the origin's zone; falls back to UTC if the browser does not know the zone. */
function hourFormatter(timeZone: string): Intl.DateTimeFormat {
  const opts: Intl.DateTimeFormatOptions = { weekday: 'short', hour: 'numeric', minute: '2-digit', timeZoneName: 'short' }
  try {
    return new Intl.DateTimeFormat('en-US', { ...opts, timeZone })
  } catch {
    return new Intl.DateTimeFormat('en-US', { ...opts, timeZone: 'UTC' })
  }
}
