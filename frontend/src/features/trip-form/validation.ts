import { parseLocalInputValue } from '../../lib/datetime'
import {
  INTERVAL_OPTIONS,
  MAX_LOAD_LB,
  PLACE_MAX_CHARS,
  PLACE_MIN_CHARS,
  parseWeight,
  type FieldErrors,
  type PlaceValue,
  type TripFormValues,
} from './model'

/**
 * The departure is wall-clock time at the *origin*, whose time zone may differ
 * from the browser's. The server enforces the exact window (15 min in the past
 * to 7 days ahead, in the origin's zone) and its error lands on this field.
 * Here we only reject what is wrong in every plausible zone, so the client never
 * refuses a time the server would accept:
 * - origin picked from suggestions: its offset is estimated from longitude
 *   (solar time), give or take 3 h for political zones and DST;
 * - origin typed: the browser's zone, give or take the widest gap between two
 *   zones (UTC-12 to UTC+14).
 */
const PAST_GRACE_MIN = 15
const MAX_DAYS_AHEAD = 7
const PICKED_SLACK_H = 3
const TYPED_SLACK_H = 26

const MILES_PER_DEG_LAT = 69.0

function placeError(v: PlaceValue, name: string): string | undefined {
  if (v.picked) return undefined
  const t = v.text.trim()
  if (!t) return `Enter the ${name}.`
  if (t.length < PLACE_MIN_CHARS) return `Enter at least ${PLACE_MIN_CHARS} characters, or pick a suggestion.`
  if (t.length > PLACE_MAX_CHARS) return `Keep it under ${PLACE_MAX_CHARS} characters.`
  return undefined
}

function approxMiles(a: { lat: number; lng: number }, b: { lat: number; lng: number }): number {
  const dLat = (a.lat - b.lat) * MILES_PER_DEG_LAT
  const dLng = (a.lng - b.lng) * MILES_PER_DEG_LAT * Math.cos(((a.lat + b.lat) / 2) * (Math.PI / 180))
  return Math.hypot(dLat, dLng)
}

function samePlace(a: PlaceValue, b: PlaceValue): boolean {
  if (a.picked && b.picked) return approxMiles(a.picked, b.picked) < 1
  const norm = (s: string) => s.trim().toLowerCase().replace(/\s+/g, ' ')
  return !!a.text.trim() && norm(a.text) === norm(b.text)
}

export function validateDeparture(
  value: string,
  now: Date = new Date(),
  origin: PlaceValue | null = null,
): string | undefined {
  if (!value.trim()) return 'Choose a departure date and time.'
  const wall = parseLocalInputValue(value)
  if (!wall) return 'Use a valid date and time.'
  let depMs: number
  let slackH: number
  if (origin?.picked) {
    const wallAsUtc = Date.UTC(wall.getFullYear(), wall.getMonth(), wall.getDate(), wall.getHours(), wall.getMinutes())
    depMs = wallAsUtc - (origin.picked.lng / 15) * 3600 * 1000
    slackH = PICKED_SLACK_H
  } else {
    depMs = wall.getTime()
    slackH = TYPED_SLACK_H
  }
  const earliest = now.getTime() - (PAST_GRACE_MIN * 60 + slackH * 3600) * 1000
  const latest = now.getTime() + (MAX_DAYS_AHEAD * 24 + slackH) * 3600 * 1000
  if (depMs < earliest) return 'Departure is in the past. Choose a time from now on.'
  if (depMs > latest) return `Forecasts reach ${MAX_DAYS_AHEAD} days ahead. Choose an earlier departure.`
  return undefined
}

export function validateLoad(raw: string): string | undefined {
  if (!raw.trim()) return 'Enter the load weight in pounds.'
  const n = parseWeight(raw)
  if (n === null) return 'Use whole pounds, numbers only.'
  if (n > MAX_LOAD_LB) return `Load can be at most ${MAX_LOAD_LB.toLocaleString('en-US')} lb.`
  return undefined
}

export function validate(v: TripFormValues, now: Date = new Date()): FieldErrors {
  const errors: FieldErrors = {}
  const o = placeError(v.origin, 'origin')
  if (o) errors.origin = o
  const d = placeError(v.destination, 'destination')
  if (d) errors.destination = d
  if (!o && !d && samePlace(v.origin, v.destination)) {
    errors.destination = 'Destination must be a different place from the origin.'
  }
  const dep = validateDeparture(v.departureLocal, now, v.origin)
  if (dep) errors.departureLocal = dep
  const load = validateLoad(v.loadWeightLb)
  if (load) errors.loadWeightLb = load
  if (!INTERVAL_OPTIONS.includes(v.intervalMi)) errors.intervalMi = 'Pick 10, 25 or 50 miles.'
  return errors
}
