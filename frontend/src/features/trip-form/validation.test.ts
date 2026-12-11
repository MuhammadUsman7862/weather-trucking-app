import { describe, expect, it } from 'vitest'
import { fieldFromServer, parseWeight, toRequest, type TripFormValues } from './model'
import { validate, validateDeparture, validateLoad } from './validation'

const NOW = new Date(2026, 11, 10, 9, 0) // browser-local 2026-12-10 09:00

function values(over: Partial<TripFormValues> = {}): TripFormValues {
  return {
    origin: { text: 'Denver, CO', picked: null },
    destination: { text: 'Chicago, IL', picked: null },
    departureLocal: '2026-12-11T08:00',
    loadWeightLb: '42,000',
    intervalMi: 25,
    ...over,
  }
}

describe('validate', () => {
  it('accepts a complete trip', () => {
    expect(validate(values(), NOW)).toEqual({})
  })

  it('requires origin and destination of at least 3 characters', () => {
    const e = validate(values({ origin: { text: '', picked: null }, destination: { text: 'NY', picked: null } }), NOW)
    expect(e.origin).toMatch(/enter the origin/i)
    expect(e.destination).toMatch(/at least 3/i)
  })

  it('accepts a short label when a suggestion was picked', () => {
    const e = validate(values({ origin: { text: 'X', picked: { label: 'X', lat: 1, lng: 2 } } }), NOW)
    expect(e.origin).toBeUndefined()
  })

  it('rejects the same place twice, by text or by coordinates', () => {
    expect(validate(values({ destination: { text: '  denver,  co ', picked: null } }), NOW).destination).toMatch(/different/)
    const a = { label: 'A', lat: 39.74, lng: -104.99 }
    const b = { label: 'B', lat: 39.745, lng: -104.995 }
    expect(
      validate(values({ origin: { text: 'A', picked: a }, destination: { text: 'B', picked: b } }), NOW).destination,
    ).toMatch(/different/)
  })

  it('flags an unknown interval', () => {
    expect(validate(values({ intervalMi: 30 as never }), NOW).intervalMi).toBeDefined()
  })
})

describe('validateLoad', () => {
  it.each([
    ['', /enter the load/i],
    ['abc', /whole pounds/i],
    ['42000.5', /whole pounds/i],
    ['-5', /whole pounds/i],
    ['80001', /at most 80,000/],
  ])('rejects %j', (raw, msg) => {
    expect(validateLoad(raw)).toMatch(msg)
  })

  it.each(['0', '80000', '42,000', '42 000'])('accepts %j', (raw) => {
    expect(validateLoad(raw)).toBeUndefined()
  })
})

describe('validateDeparture', () => {
  it('requires a well-formed date', () => {
    expect(validateDeparture('', NOW)).toMatch(/choose/i)
    expect(validateDeparture('2026-02-30T08:00', NOW)).toMatch(/valid/i)
    expect(validateDeparture('tomorrow', NOW)).toMatch(/valid/i)
  })

  it('rejects clearly past or too-far times for a typed origin, with time-zone slack', () => {
    expect(validateDeparture('2026-12-08T09:00', NOW)).toMatch(/past/i)
    expect(validateDeparture('2026-12-09T12:00', NOW)).toBeUndefined() // could be "now" somewhere
    expect(validateDeparture('2026-12-19T12:00', NOW)).toMatch(/7 days/)
  })

  it('uses the picked origin longitude to tighten the check', () => {
    // Denver is about UTC-7 by longitude; the check allows 15 min + 3 h of slack around that.
    const now = new Date(Date.UTC(2026, 11, 10, 16, 0)) // 09:00 in Denver
    const denver = { text: 'Denver', picked: { label: 'Denver', lat: 39.74, lng: -104.99 } }
    expect(validateDeparture('2026-12-10T09:00', now, denver)).toBeUndefined()
    expect(validateDeparture('2026-12-10T04:00', now, denver)).toMatch(/past/i) // 5 h ago there
  })
})

describe('model helpers', () => {
  it('parses weights', () => {
    expect(parseWeight('42,000')).toBe(42000)
    expect(parseWeight('4.2')).toBeNull()
  })

  it('builds the API request, preferring picked coordinates', () => {
    const req = toRequest(
      values({ origin: { text: 'Denver', picked: { label: 'Denver, CO', lat: 39.7, lng: -105 } }, intervalMi: 10 }),
    )
    expect(req).toEqual({
      origin: { label: 'Denver, CO', lat: 39.7, lng: -105 },
      destination: { query: 'Chicago, IL' },
      departure_local: '2026-12-11T08:00',
      load_weight_lb: 42000,
      interval_mi: 10,
    })
  })

  it('maps server field names to form fields', () => {
    expect(fieldFromServer('origin.lat')).toBe('origin')
    expect(fieldFromServer('departure_local')).toBe('departureLocal')
    expect(fieldFromServer('load_weight_lb')).toBe('loadWeightLb')
    expect(fieldFromServer('hours')).toBeNull()
    expect(fieldFromServer(undefined)).toBeNull()
  })
})
