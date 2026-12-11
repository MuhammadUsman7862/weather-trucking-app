import { useEffect, useRef } from 'react'
import type { TripPlan } from '../../api/types'
import { Banner } from '../../components/Banner'
import { HazardList } from './HazardList'
import { RouteCard } from './RouteCard'
import { RouteComparison } from './RouteComparison'

interface Props {
  plan: TripPlan
  selectedRouteId: string | null
  onSelectRoute: (id: string) => void
}

export function RouteResults({ plan, selectedRouteId, onSelectRoute }: Props) {
  // A source can be a list ("here,mock" when one place fell back to simulated data).
  const simulated = Object.entries(plan.data_sources).filter(([, src]) => String(src).split(',').includes('mock'))
  const selected = plan.routes.find((r) => r.id === selectedRouteId) ?? plan.routes[0]
  const warnings = [...plan.warnings, ...(selected?.warnings ?? [])]
  const headingRef = useRef<HTMLHeadingElement>(null)

  // Bring a new plan into view and move focus to it, so keyboard and screen-reader users land on the result.
  useEffect(() => {
    const h = headingRef.current
    if (!h) return
    h.focus({ preventScroll: true })
    scrollIntoContainer(h)
  }, [plan.trip_id])

  return (
    <section className="results" aria-labelledby="results-title">
      <h2 id="results-title" className="section-title" ref={headingRef} tabIndex={-1}>
        {plan.routes.length} route{plan.routes.length === 1 ? '' : 's'} · {plan.request.origin.label} → {plan.request.destination.label}
      </h2>

      {simulated.length > 0 && (
        <Banner tone="info" title="Sample data">
          <p>
            The server has no live key for {simulated.map(([k]) => k).join(', ')}, so these results are simulated. Do not
            use them to drive.
          </p>
        </Banner>
      )}

      {!plan.safe_route_available && (
        <Banner tone="error" title="No safe route right now">
          <p>Every route crosses a No Travel stretch at this departure time. Try leaving later or earlier.</p>
        </Banner>
      )}

      {warnings.length > 0 && (
        <Banner tone="warning" title={warnings.length === 1 ? 'Heads up' : `${warnings.length} notes`}>
          <ul className="plain-list">
            {warnings.map((w) => (
              <li key={w}>{w}</li>
            ))}
          </ul>
        </Banner>
      )}

      <RouteComparison plan={plan} selectedRouteId={selected?.id ?? null} onSelectRoute={onSelectRoute} />

      <ol className="route-list" aria-label="Routes, best first">
        {plan.routes.map((r) => (
          <RouteCard key={r.id} route={r} selected={r.id === selected?.id} onSelect={() => onSelectRoute(r.id)} />
        ))}
      </ol>

      {selected && (
        <div className="hazards">
          <h3 className="section-title section-title--sm">Watch out on route {selected.rank}</h3>
          <HazardList route={selected} />
        </div>
      )}
    </section>
  )
}

/** Scrolls only the nearest scrolling ancestor (the side panel on desktop, the page on mobile). */
function scrollIntoContainer(el: HTMLElement) {
  for (let p = el.parentElement; p; p = p.parentElement) {
    const oy = getComputedStyle(p).overflowY
    if ((oy === 'auto' || oy === 'scroll') && p.scrollHeight > p.clientHeight) {
      const top = el.getBoundingClientRect().top - p.getBoundingClientRect().top + p.scrollTop - 12
      p.scrollTo({ top, behavior: 'smooth' })
      return
    }
  }
  window.scrollTo({ top: el.getBoundingClientRect().top + window.scrollY - 70, behavior: 'smooth' })
}
