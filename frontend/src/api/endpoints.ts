import { request } from './client'
import type { HeatmapResponse, Health, PlaceSuggestions, TripPlan, TripPlanRequest } from './types'

export function planTrip(body: TripPlanRequest, signal?: AbortSignal): Promise<TripPlan> {
  return request<TripPlan>('/trips/plan', { method: 'POST', body, signal, timeoutMs: 90_000 })
}

export function getTrip(tripId: string, signal?: AbortSignal): Promise<TripPlan> {
  return request<TripPlan>(`/trips/${encodeURIComponent(tripId)}`, { signal })
}

export function suggestPlaces(
  q: string,
  opts: { near?: { lat: number; lng: number }; limit?: number; signal?: AbortSignal } = {},
): Promise<PlaceSuggestions> {
  return request<PlaceSuggestions>('/places/suggest', {
    query: { q, limit: opts.limit ?? 5, at: opts.near ? `${opts.near.lat},${opts.near.lng}` : undefined },
    signal: opts.signal,
    timeoutMs: 10_000,
  })
}

export function getHealth(signal?: AbortSignal): Promise<Health> {
  return request<Health>('/health', { signal, timeoutMs: 8_000 })
}

export function getHeatmap(tripId: string, signal?: AbortSignal): Promise<HeatmapResponse> {
  return request<HeatmapResponse>(`/trips/${encodeURIComponent(tripId)}/heatmap`, {
    query: { hours: '0-48' },
    signal,
    timeoutMs: 60_000,
  })
}
