import {
  LngLatBounds,
  Map as MapLibreMap,
  Marker,
  NavigationControl,
  Popup,
  ScaleControl,
  setWorkerUrl,
  type GeoJSONSource,
  type MapLayerMouseEvent,
} from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url'
import { useEffect, useMemo, useRef, useState } from 'react'
import type { TripPlan } from '../../api/types'
import { loadBasemap } from './basemap'
import { HEAT_SCALES, heatFillColor, riskColorExpression, type HeatVariable } from './layers'
import {
  checkpointHours,
  checkpointPoints,
  heatCells,
  midpoint,
  planBounds,
  riskSegments,
  routeLines,
  truckAt,
  type RouteGeometry,
} from './mapData'
import { cellPopup, checkpointPopup } from './popups'
import type { Heatmap } from './useHeatmap'

// MapLibre finds its worker next to its own module, which bundlers move; point it at the emitted file.
setWorkerUrl(workerUrl)

export interface MapViewProps {
  plan: TripPlan
  geoms: RouteGeometry[]
  selectedRouteId: string | null
  onSelectRoute: (id: string) => void
  heatmap: Heatmap | null
  variable: HeatVariable
  hour: number
  showHeatmap: boolean
  formatHour: (hour: number) => string
  onBasemapFallback?: () => void
}

const EMPTY = { type: 'FeatureCollection', features: [] } as GeoJSON.FeatureCollection
/** Keep routes clear of the legend (top left) and the time slider (bottom). */
function fitPadding(el: HTMLElement | null) {
  const wide = (el?.clientWidth ?? 0) > 760
  return { top: wide ? 50 : 230, bottom: 150, left: wide ? 330 : 30, right: 60 }
}

/**
 * The MapLibre map, driven imperatively: React decides *what* to show, effects
 * push it into map sources. Scrubbing the hour only calls setFeatureState for
 * cells whose value changed, coalesced to one pass per animation frame, so the
 * source data (and its worker re-tiling) is never touched while scrubbing.
 */
export default function MapView(props: MapViewProps) {
  const { plan, geoms, selectedRouteId, heatmap, variable, hour, showHeatmap } = props
  const containerRef = useRef<HTMLDivElement>(null)
  const mapRef = useRef<MapLibreMap | null>(null)
  const [ready, setReady] = useState(false)
  // Latest props for map event handlers, which are bound once.
  const live = useRef(props)
  useEffect(() => {
    live.current = props
  })

  // ---- Create the map once ------------------------------------------------
  useEffect(() => {
    const controller = new AbortController()
    let map: MapLibreMap | null = null
    let observer: ResizeObserver | null = null
    loadBasemap(controller.signal)
      .then(({ style, fallback }) => {
        if (controller.signal.aborted || !containerRef.current) return
        if (fallback) live.current.onBasemapFallback?.()
        const bounds = planBounds(live.current.plan)
        map = new MapLibreMap({
          container: containerRef.current,
          style,
          bounds: bounds ?? undefined,
          fitBoundsOptions: { padding: fitPadding(containerRef.current) },
          attributionControl: { compact: true },
          dragRotate: false,
          pitchWithRotate: false,
        })
        mapRef.current = map
        map.addControl(new NavigationControl({ showCompass: false }), 'top-right')
        map.addControl(new ScaleControl({ unit: 'imperial' }), 'bottom-right')
        map.touchZoomRotate.disableRotation()
        map.on('load', () => {
          addLayers(map!, live.current.variable)
          bindInteractions(map!, live)
          setReady(true)
        })
        observer = new ResizeObserver(() => map?.resize())
        observer.observe(containerRef.current)
      })
      .catch(() => {})
    return () => {
      controller.abort()
      observer?.disconnect()
      map?.remove()
      mapRef.current = null
      setReady(false)
    }
  }, [])

  // ---- Routes, rank badges, origin/destination, fit --------------------------
  const markersRef = useRef<Marker[]>([])
  useEffect(() => {
    const map = mapRef.current
    if (!ready || !map) return
    for (const m of markersRef.current) m.remove()
    const markers: Marker[] = []
    plan.routes.forEach((r, i) => {
      const badge = document.createElement('button')
      badge.type = 'button'
      badge.className = `rank-marker${r.recommended ? ' rank-marker--rec' : ''}`
      badge.textContent = String(r.rank)
      badge.dataset.routeId = r.id
      badge.setAttribute('aria-label', `Select route ${r.rank}${r.recommended ? ' (recommended)' : ''}`)
      badge.addEventListener('click', (e) => {
        e.stopPropagation()
        live.current.onSelectRoute(r.id)
      })
      // Stagger badges along the line so overlapping routes don't stack them.
      markers.push(new Marker({ element: badge }).setLngLat(midpoint(geoms[i], 0.35 + 0.15 * i)).addTo(map))
    })
    const o = plan.request.origin
    const d = plan.request.destination
    markers.push(endpointMarker('A', `Origin: ${o.label}`).setLngLat([o.lng, o.lat]).addTo(map))
    markers.push(endpointMarker('B', `Destination: ${d.label}`).setLngLat([d.lng, d.lat]).addTo(map))
    markersRef.current = markers

    const b = planBounds(plan)
    if (b) map.fitBounds(new LngLatBounds(b[0], b[1]), { padding: fitPadding(containerRef.current), duration: 600 })
    return () => {
      for (const m of markers) m.remove()
    }
  }, [ready, plan, geoms])

  // ---- Selected route: risk-coloured line and checkpoints --------------------
  const selectedIndex = useMemo(() => {
    const i = plan.routes.findIndex((r) => r.id === selectedRouteId)
    return i >= 0 ? i : 0
  }, [plan, selectedRouteId])

  useEffect(() => {
    const map = mapRef.current
    if (!ready || !map) return
    const route = plan.routes[selectedIndex]
    src(map, 'routes').setData(routeLines(plan, geoms, route?.id ?? null))
    src(map, 'risk').setData(route ? riskSegments(route, geoms[selectedIndex]) : EMPTY)
    src(map, 'checkpoints').setData(route ? checkpointPoints(route) : EMPTY)
    for (const m of markersRef.current) {
      const el = m.getElement()
      if (el.dataset.routeId) el.classList.toggle('is-selected', el.dataset.routeId === route?.id)
    }
  }, [ready, plan, geoms, selectedIndex])

  // ---- Heatmap cells ---------------------------------------------------------
  const applied = useRef<{ values: Int16Array | null; variable: HeatVariable | null }>({ values: null, variable: null })
  useEffect(() => {
    const map = mapRef.current
    if (!ready || !map) return
    map.removeFeatureState({ source: 'heat' })
    src(map, 'heat').setData(heatmap ? heatCells(heatmap) : EMPTY)
    applied.current = { values: heatmap ? new Int16Array(heatmap.grid.corridor_points).fill(-2) : null, variable: null }
  }, [ready, heatmap])

  useEffect(() => {
    const map = mapRef.current
    if (!ready || !map) return
    map.setPaintProperty('heat-fill', 'fill-color', heatFillColor(variable))
  }, [ready, variable])

  useEffect(() => {
    const map = mapRef.current
    if (!ready || !map) return
    map.setLayoutProperty('heat-fill', 'visibility', showHeatmap ? 'visible' : 'none')
  }, [ready, showHeatmap])

  // Scrubbing: coalesce to one update per frame and only touch changed cells.
  useEffect(() => {
    const map = mapRef.current
    if (!ready || !map || !heatmap) return
    const raf = requestAnimationFrame(() => {
      const frame = heatmap.frames[variable]?.[Math.min(hour, heatmap.hours - 1)]
      const cache = applied.current
      if (!frame || !cache.values) return
      const n = cache.values.length
      for (let i = 0; i < n; i++) {
        const v = frame[i]
        if (cache.values[i] !== v) {
          map.setFeatureState({ source: 'heat', id: i }, { v })
          cache.values[i] = v
        }
      }
      cache.variable = variable
    })
    return () => cancelAnimationFrame(raf)
  }, [ready, heatmap, variable, hour])

  // ---- Truck position at the slider hour -------------------------------------
  const truckRef = useRef<Marker | null>(null)
  const hoursByRoute = useMemo(
    () => (heatmap ? plan.routes.map((r) => checkpointHours(r, heatmap.start_utc)) : null),
    [plan, heatmap],
  )
  useEffect(() => {
    const map = mapRef.current
    if (!ready || !map) return
    const route = plan.routes[selectedIndex]
    if (!hoursByRoute || !route || !route.checkpoints.length) {
      truckRef.current?.remove()
      truckRef.current = null
      return
    }
    const { at, status } = truckAt(route, geoms[selectedIndex], hoursByRoute[selectedIndex], hour)
    if (!truckRef.current) {
      const el = document.createElement('div')
      el.className = 'truck-marker'
      el.setAttribute('aria-hidden', 'true')
      el.innerHTML =
        '<svg viewBox="0 0 24 24" width="18" height="18"><path fill="currentColor" d="M3 6h11v9H3zM15 9h3.5l2.5 3.5V15h-6z"/><circle cx="7" cy="17" r="1.8" fill="currentColor"/><circle cx="17.5" cy="17" r="1.8" fill="currentColor"/></svg>'
      truckRef.current = new Marker({ element: el }).setLngLat(at).addTo(map)
    } else {
      truckRef.current.setLngLat(at)
    }
    truckRef.current.getElement().dataset.status = status
  }, [ready, plan, geoms, selectedIndex, hoursByRoute, hour])

  useEffect(
    () => () => {
      truckRef.current?.remove()
      truckRef.current = null
    },
    [],
  )

  return <div ref={containerRef} className="map-canvas" role="region" aria-label="Route map" />
}

function src(map: MapLibreMap, id: string): GeoJSONSource {
  return map.getSource(id) as GeoJSONSource
}

function endpointMarker(letter: string, title: string): Marker {
  const el = document.createElement('div')
  el.className = 'endpoint-marker'
  el.textContent = letter
  el.title = title
  el.setAttribute('role', 'img')
  el.setAttribute('aria-label', title)
  return new Marker({ element: el })
}

function addLayers(map: MapLibreMap, variable: HeatVariable) {
  for (const id of ['heat', 'routes', 'risk', 'checkpoints']) {
    map.addSource(id, { type: 'geojson', data: EMPTY, promoteId: id === 'checkpoints' ? 'index' : undefined })
  }
  // Heat goes under the basemap's labels so place names stay readable.
  const firstSymbol = map.getStyle().layers.find((l) => l.type === 'symbol')?.id
  map.addLayer(
    {
      id: 'heat-fill',
      type: 'fill',
      source: 'heat',
      paint: { 'fill-color': heatFillColor(variable), 'fill-opacity': 0.55, 'fill-antialias': false },
    },
    firstSymbol,
  )
  map.addLayer({
    id: 'route-alt',
    type: 'line',
    source: 'routes',
    filter: ['!', ['get', 'selected']],
    layout: { 'line-join': 'round', 'line-cap': 'round' },
    paint: { 'line-color': '#4b5b73', 'line-width': 4, 'line-opacity': 0.75, 'line-dasharray': [2, 1.5] },
  })
  map.addLayer({
    id: 'route-alt-hit',
    type: 'line',
    source: 'routes',
    filter: ['!', ['get', 'selected']],
    paint: { 'line-color': '#000', 'line-width': 18, 'line-opacity': 0 },
  })
  map.addLayer({
    id: 'route-casing',
    type: 'line',
    source: 'routes',
    filter: ['get', 'selected'],
    layout: { 'line-join': 'round', 'line-cap': 'round' },
    paint: { 'line-color': '#0f1b2d', 'line-width': 10 },
  })
  map.addLayer({
    id: 'risk-line',
    type: 'line',
    source: 'risk',
    layout: { 'line-join': 'round', 'line-cap': 'round' },
    paint: { 'line-color': riskColorExpression, 'line-width': 6 },
  })
  map.addLayer({
    id: 'cp-circle',
    type: 'circle',
    source: 'checkpoints',
    paint: {
      'circle-color': riskColorExpression,
      'circle-radius': ['interpolate', ['linear'], ['zoom'], 3, 3.5, 8, 6.5, 12, 9],
      'circle-stroke-color': '#ffffff',
      'circle-stroke-width': ['case', ['boolean', ['feature-state', 'hover'], false], 3, 1.5],
    },
  })
}

function bindInteractions(map: MapLibreMap, live: { current: MapViewProps }) {
  const popup = new Popup({ closeButton: true, maxWidth: '300px', offset: 10 })
  let hovered: number | null = null

  map.on('click', 'cp-circle', (e: MapLayerMouseEvent) => {
    const f = e.features?.[0]
    if (!f) return
    const { plan } = live.current
    const route = plan.routes.find((r) => r.id === f.properties.routeId)
    const cp = route?.checkpoints.find((c) => c.index === Number(f.properties.index))
    if (!route || !cp) return
    popup.setLngLat([cp.lng, cp.lat]).setDOMContent(checkpointPopup(cp, route.rank)).addTo(map)
  })
  map.on('click', 'route-alt-hit', (e: MapLayerMouseEvent) => {
    if (map.queryRenderedFeatures(e.point, { layers: ['cp-circle'] }).length) return
    const id = e.features?.[0]?.properties.id
    if (typeof id === 'string') live.current.onSelectRoute(id)
  })
  map.on('click', 'heat-fill', (e: MapLayerMouseEvent) => {
    if (map.queryRenderedFeatures(e.point, { layers: ['cp-circle', 'route-alt-hit', 'risk-line'] }).length) return
    const { heatmap, variable, hour, formatHour } = live.current
    const id = e.features?.[0]?.id
    if (!heatmap || typeof id !== 'number') return
    const v = heatmap.frames[variable]?.[hour]?.[id]
    if (v === undefined) return
    const scale = HEAT_SCALES[variable]
    popup.setLngLat(e.lngLat).setDOMContent(cellPopup(scale.short, v < 0 ? 'no forecast' : scale.format(v), formatHour(hour))).addTo(map)
  })

  for (const layer of ['cp-circle', 'route-alt-hit']) {
    map.on('mouseenter', layer, () => (map.getCanvas().style.cursor = 'pointer'))
    map.on('mouseleave', layer, () => (map.getCanvas().style.cursor = ''))
  }
  map.on('mousemove', 'cp-circle', (e: MapLayerMouseEvent) => {
    const id = e.features?.[0]?.id
    if (typeof id !== 'number' || id === hovered) return
    if (hovered !== null) map.setFeatureState({ source: 'checkpoints', id: hovered }, { hover: false })
    hovered = id
    map.setFeatureState({ source: 'checkpoints', id }, { hover: true })
  })
  map.on('mouseleave', 'cp-circle', () => {
    if (hovered !== null) map.setFeatureState({ source: 'checkpoints', id: hovered }, { hover: false })
    hovered = null
  })
}
