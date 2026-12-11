import { useState } from 'react'
import { ErrorBoundary } from './components/ErrorBoundary'
import { ServerStatus } from './components/ServerStatus'
import { MapPanel } from './features/map/MapPanel'
import { RouteResults } from './features/results/RouteResults'
import { TripForm } from './features/trip-form/TripForm'
import { useTripPlan } from './features/trip-form/useTripPlan'

export default function App() {
  const { state, submit, cancel, dismissError } = useTripPlan()
  const plan = state.status === 'success' ? state.plan : null
  const [picked, setPicked] = useState<{ tripId: string; routeId: string } | null>(null)

  // The driver's pick for this plan, else the recommended route, else the top-ranked one.
  const selectedRouteId = plan
    ? picked?.tripId === plan.trip_id
      ? picked.routeId
      : (plan.recommended_route_id ?? plan.routes[0]?.id ?? null)
    : null
  const setSelectedRouteId = (routeId: string) => plan && setPicked({ tripId: plan.trip_id, routeId })

  return (
    <div className="app">
      <header className="app-header">
        <div className="brand">
          <svg viewBox="0 0 24 24" width="26" height="26" aria-hidden="true">
            <path fill="currentColor" d="M3 6h11v9h-1.2a2.5 2.5 0 0 0-4.6 0H5.5a2.5 2.5 0 0 0-2.5-.5V6Zm12 3h3.5l2.5 3.5V15h-.7a2.5 2.5 0 0 0-4.6 0H15V9ZM7 15.5a1.5 1.5 0 1 1 0 3 1.5 1.5 0 0 1 0-3Zm10.5 0a1.5 1.5 0 1 1 0 3 1.5 1.5 0 0 1 0-3Z" />
          </svg>
          <span className="brand__name">Weather-Aware Truck Routing</span>
        </div>
        <ServerStatus />
      </header>

      <main className="app-main">
        <aside className="side-panel" aria-label="Trip planner">
          <section className="card" aria-labelledby="plan-title">
            <h1 id="plan-title" className="section-title">
              Plan a trip
            </h1>
            <TripForm state={state} onSubmit={submit} onCancel={cancel} onDismissError={dismissError} />
          </section>

          {plan && (
            <div className="card">
              <RouteResults plan={plan} selectedRouteId={selectedRouteId} onSelectRoute={setSelectedRouteId} />
            </div>
          )}
        </aside>

        <ErrorBoundary
          resetKey={plan?.trip_id}
          fallback={(error, reset) => (
            <section className="map-panel" aria-label="Map">
              <div className="map-panel__placeholder" role="alert">
                <p>
                  <strong>The map could not be shown.</strong>
                </p>
                <p>{/webgl/i.test(error.message) ? 'This browser or device does not support WebGL, which the map needs.' : error.message}</p>
                <p>Routes, checkpoints and the comparison are still in the panel.</p>
                <button type="button" className="btn btn--secondary" onClick={reset}>
                  Try again
                </button>
              </div>
            </section>
          )}
        >
          <MapPanel plan={plan} selectedRouteId={selectedRouteId} onSelectRoute={setSelectedRouteId} />
        </ErrorBoundary>
      </main>
    </div>
  )
}
