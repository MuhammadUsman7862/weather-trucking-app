import type { Route, TripPlan } from '../api/types'

export function jsonResponse(body: unknown, status = 200, headers: Record<string, string> = {}): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json', ...headers } })
}

export function makeRoute(over: Partial<Route> = {}): Route {
  return {
    id: 'r1', rank: 1, recommended: true, decided_by: 'fewest Severe miles', label: 'via I-80',
    distance_mi: 1000, duration_s: 54000, time_vs_fastest_s: 0,
    arrival_utc: '2026-12-12T06:00:00Z', arrival_local: '2026-12-12T00:00:00-06:00',
    polyline: 'BF', polyline_format: 'here_flexible_polyline', bbox: [-105, 39, -87, 42],
    summary: {
      miles_by_level: { low: 900, moderate: 50, high: 50, severe: 0, no_travel: 0, unknown: 0 },
      avg_risk: 0.2, worst_level: 'high', weather_coverage: 1, forecast_incomplete: false,
      has_no_travel: false, no_travel_checkpoints: [],
    },
    checkpoints: [
      {
        index: 3, kind: 'interval', distance_mi: 75, segment_mi: 25, lat: 40, lng: -103,
        eta_utc: '2026-12-11T16:20:00Z', eta_local: '2026-12-11T09:20:00-07:00', timezone: 'America/Denver',
        weather: { wind_mph: 41.2, gust_mph: 55, rain_in_hr: 0, snow_in_hr: 0.4, forecast_hour_utc: '' },
        risk: { level: 'high', score: 2, reasons: ['Wind 41.2 mph is high'] },
      },
    ],
    warnings: [],
    ...over,
  }
}

export function makePlan(over: Partial<TripPlan> = {}): TripPlan {
  return {
    trip_id: '00000000-0000-0000-0000-000000000001',
    request: {
      origin: { label: 'Denver, CO', lat: 39.74, lng: -104.99 },
      destination: { label: 'Chicago, IL', lat: 41.88, lng: -87.63 },
      departure_local: '2026-12-11T08:00-07:00', departure_utc: '2026-12-11T15:00:00Z',
      timezone: 'America/Denver', load_weight_lb: 42000, gross_weight_lb: 77000, interval_mi: 25,
    },
    data_sources: { geocoding: 'here', routing: 'here', weather: 'open_meteo' },
    recommended_route_id: 'r1',
    safe_route_available: true,
    routes: [makeRoute(), makeRoute({ id: 'r2', rank: 2, recommended: false, label: 'via I-70', duration_s: 58000, time_vs_fastest_s: 4000 })],
    warnings: [],
    ...over,
  }
}
