import { useCallback, useEffect, useRef, useState } from 'react'
import { isAbortError } from '../../api/client'
import { planTrip } from '../../api/endpoints'
import type { TripPlan, TripPlanRequest } from '../../api/types'

export type PlanState =
  | { status: 'idle' }
  | { status: 'loading'; request: TripPlanRequest; startedAt: number }
  | { status: 'success'; request: TripPlanRequest; plan: TripPlan }
  | { status: 'error'; request: TripPlanRequest; error: unknown; at: number }

/** Runs POST /trips/plan. A new submit cancels the one in flight; `cancel` returns to the last state. */
export function useTripPlan() {
  const [state, setState] = useState<PlanState>({ status: 'idle' })
  const controllerRef = useRef<AbortController | null>(null)
  const previousRef = useRef<PlanState>({ status: 'idle' })

  useEffect(() => () => controllerRef.current?.abort(), [])

  const submit = useCallback(async (request: TripPlanRequest) => {
    controllerRef.current?.abort()
    const controller = new AbortController()
    controllerRef.current = controller
    setState((prev) => {
      if (prev.status !== 'loading') previousRef.current = prev
      return { status: 'loading', request, startedAt: Date.now() }
    })
    try {
      const plan = await planTrip(request, controller.signal)
      if (!controller.signal.aborted) setState({ status: 'success', request, plan })
    } catch (error) {
      if (isAbortError(error) || controller.signal.aborted) return
      setState({ status: 'error', request, error, at: Date.now() })
    } finally {
      if (controllerRef.current === controller) controllerRef.current = null
    }
  }, [])

  const cancel = useCallback(() => {
    controllerRef.current?.abort()
    controllerRef.current = null
    setState(previousRef.current)
  }, [])

  const dismissError = useCallback(() => {
    setState((s) => (s.status === 'error' ? { status: 'idle' } : s))
  }, [])

  return { state, submit, cancel, dismissError }
}
