/** Types mirroring the Django API contract (backend/README.md, /api/v1). */

export type RiskLevel = 'low' | 'moderate' | 'high' | 'severe' | 'no_travel' | 'unknown'
export type IntervalMi = 10 | 25 | 50

export interface PickedPlace {
  label: string
  lat: number
  lng: number
}

/** A place in a plan request: a picked suggestion, or free text the server geocodes. */
export type PlaceInput = PickedPlace | { query: string }

export interface TripPlanRequest {
  origin: PlaceInput
  destination: PlaceInput
  /** Wall-clock time at the origin, YYYY-MM-DDTHH:MM. */
  departure_local: string
  load_weight_lb: number
  interval_mi: IntervalMi
}

export interface Weather {
  wind_mph: number | null
  gust_mph: number | null
  rain_in_hr: number | null
  snow_in_hr: number | null
  forecast_hour_utc: string
}

export interface CheckpointRisk {
  level: RiskLevel
  score: number | null
  wind?: RiskLevel
  rain?: RiskLevel
  snow?: RiskLevel
  load_rule?: string | null
  reasons: string[]
}

export interface Checkpoint {
  index: number
  kind: string
  distance_mi: number
  segment_mi: number
  lat: number
  lng: number
  eta_utc: string
  eta_local: string
  timezone: string
  weather: Weather | null
  risk: CheckpointRisk
}

export interface RouteSummary {
  miles_by_level: Record<RiskLevel, number>
  avg_risk: number | null
  worst_level: RiskLevel
  weather_coverage: number
  forecast_incomplete: boolean
  has_no_travel: boolean
  no_travel_checkpoints: number[]
}

export interface Route {
  id: string
  rank: number
  recommended: boolean
  decided_by: string | null
  label: string
  distance_mi: number
  duration_s: number
  time_vs_fastest_s: number
  arrival_utc: string
  arrival_local: string
  polyline: string
  polyline_format: string
  bbox: [number, number, number, number]
  summary: RouteSummary
  checkpoints: Checkpoint[]
  warnings: string[]
}

export interface ResolvedPlace extends PickedPlace {
  [key: string]: unknown
}

export interface TripPlan {
  trip_id: string
  request: {
    origin: ResolvedPlace
    destination: ResolvedPlace
    departure_local: string
    departure_utc: string
    timezone: string
    load_weight_lb: number
    gross_weight_lb: number
    interval_mi: IntervalMi
  }
  data_sources: Record<string, string>
  recommended_route_id: string | null
  safe_route_available: boolean
  routes: Route[]
  warnings: string[]
}

export interface PlaceSuggestions {
  items: PickedPlace[]
  source: string
  warnings: string[]
}

export interface Health {
  status: string
  providers: Record<string, unknown>
}

/** Error codes the API returns, plus the client's own transport failures. */
export type ErrorCode =
  | 'validation_error'
  | 'invalid_json'
  | 'not_found'
  | 'method_not_allowed'
  | 'geocode_not_found'
  | 'geocode_ambiguous'
  | 'no_truck_route'
  | 'departure_out_of_range'
  | 'rate_limited'
  | 'provider_error'
  | 'provider_not_configured'
  | 'internal_error'
  | 'network_error'
  | 'timeout'
  | 'bad_response'
  | (string & {})

export interface ApiErrorBody {
  error: {
    code: ErrorCode
    message: string
    field?: string
    details?: { candidates?: PickedPlace[]; [key: string]: unknown }
  }
}

export interface HeatmapResponse {
  trip_id: string
  start_utc: string
  hour_from: number
  hour_to: number
  times_utc: string[]
  grid: { cell_deg: number; buffer_mi: number; corridor_points: number; total_points: number }
  points: { lat: number[]; lng: number[] }
  routes: { id: string; checkpoint_points: number[]; checkpoint_eta_hours: number[] }[]
  /** frames[variable][hour][point]; -1 = no forecast. */
  frames: Partial<Record<'risk' | 'wind_mph' | 'rain_in_hr_x100' | 'snow_in_hr_x100', number[][]>>
  encoding: Record<string, unknown>
  data_source: string
  warnings: string[]
}
