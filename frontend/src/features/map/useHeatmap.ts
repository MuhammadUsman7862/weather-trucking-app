import { useCallback, useEffect, useState } from 'react'
import { isAbortError } from '../../api/client'
import { getHeatmap } from '../../api/endpoints'
import type { HeatmapResponse } from '../../api/types'
import type { HeatVariable } from './layers'

/** The heatmap with each frame packed into an Int16Array, so the slider only indexes typed arrays. */
export interface Heatmap extends Omit<HeatmapResponse, 'frames'> {
  frames: Partial<Record<HeatVariable, Int16Array[]>>
  hours: number
}

export type HeatmapState =
  | { status: 'idle' }
  | { status: 'loading' }
  | { status: 'ready'; data: Heatmap }
  | { status: 'error'; error: unknown }

export function packHeatmap(r: HeatmapResponse): Heatmap {
  const frames: Heatmap['frames'] = {}
  for (const [k, rows] of Object.entries(r.frames)) {
    if (rows) frames[k as HeatVariable] = rows.map((row) => Int16Array.from(row))
  }
  return { ...r, frames, hours: r.times_utc.length }
}

/** Loads GET /trips/{id}/heatmap once per trip (all variables, 0–48 h). */
export function useHeatmap(tripId: string | null) {
  const [state, setState] = useState<{ tripId: string | null; value: HeatmapState }>({ tripId: null, value: { status: 'idle' } })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    if (!tripId) return
    const controller = new AbortController()
    getHeatmap(tripId, controller.signal)
      .then((r) => setState({ tripId, value: { status: 'ready', data: packHeatmap(r) } }))
      .catch((error) => {
        if (!isAbortError(error)) setState({ tripId, value: { status: 'error', error } })
      })
    return () => controller.abort()
  }, [tripId, attempt])

  const retry = useCallback(() => {
    setState({ tripId: null, value: { status: 'idle' } })
    setAttempt((a) => a + 1)
  }, [])

  // Anything not for the current trip is stale: the new one is loading.
  const value: HeatmapState = !tripId ? { status: 'idle' } : state.tripId === tripId ? state.value : { status: 'loading' }
  return { state: value, retry }
}
