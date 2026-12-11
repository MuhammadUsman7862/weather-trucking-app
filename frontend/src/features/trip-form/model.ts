import type { IntervalMi, PickedPlace, PlaceInput, TripPlanRequest } from '../../api/types'

export const INTERVAL_OPTIONS: readonly IntervalMi[] = [10, 25, 50]
export const DEFAULT_INTERVAL: IntervalMi = 25
export const MAX_LOAD_LB = 80_000
export const PLACE_MIN_CHARS = 3
export const PLACE_MAX_CHARS = 200

/** What the driver typed, plus the suggestion they picked (if the text still matches it). */
export interface PlaceValue {
  text: string
  picked: PickedPlace | null
}

export interface TripFormValues {
  origin: PlaceValue
  destination: PlaceValue
  departureLocal: string
  loadWeightLb: string
  intervalMi: IntervalMi
}

export type FieldName = 'origin' | 'destination' | 'departureLocal' | 'loadWeightLb' | 'intervalMi'
export const FIELD_ORDER: readonly FieldName[] = ['origin', 'destination', 'departureLocal', 'loadWeightLb', 'intervalMi']

export type FieldErrors = Partial<Record<FieldName, string>>

export const emptyPlace = (): PlaceValue => ({ text: '', picked: null })

/** Accepts "42000", "42,000" or "42 000". Returns null if not a whole number. */
export function parseWeight(raw: string): number | null {
  const cleaned = raw.replace(/[,\s_]/g, '')
  if (!/^\d+$/.test(cleaned)) return null
  return Number(cleaned)
}

export function toPlaceInput(v: PlaceValue): PlaceInput {
  if (v.picked) return { label: v.picked.label, lat: v.picked.lat, lng: v.picked.lng }
  return { query: v.text.trim() }
}

export function toRequest(v: TripFormValues): TripPlanRequest {
  return {
    origin: toPlaceInput(v.origin),
    destination: toPlaceInput(v.destination),
    departure_local: v.departureLocal,
    load_weight_lb: parseWeight(v.loadWeightLb) ?? 0,
    interval_mi: v.intervalMi,
  }
}

/** Maps a server error `field` (e.g. "origin.lat", "load_weight_lb") onto a form field. */
export function fieldFromServer(field: string | undefined): FieldName | null {
  if (!field) return null
  const head = field.split('.')[0]
  switch (head) {
    case 'origin':
    case 'destination':
      return head
    case 'departure_local':
      return 'departureLocal'
    case 'load_weight_lb':
      return 'loadWeightLb'
    case 'interval_mi':
      return 'intervalMi'
    default:
      return null
  }
}
