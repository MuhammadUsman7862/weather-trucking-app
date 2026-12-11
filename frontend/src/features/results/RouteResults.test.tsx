import { fireEvent, render, screen, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { makePlan, makeRoute } from '../../test/fixtures'
import { RouteResults } from './RouteResults'

describe('RouteResults', () => {
  it('explains the pick and highlights the deciding row', () => {
    const plan = makePlan()
    plan.routes[1].summary = { ...plan.routes[1].summary, miles_by_level: { ...plan.routes[1].summary.miles_by_level, high: 120 } }
    render(<RouteResults plan={plan} selectedRouteId="r1" onSelectRoute={() => {}} />)
    expect(screen.getByText('Why route 1 is recommended')).toBeInTheDocument()
    expect(screen.getByText(/fewest High miles: 50 mi vs 120 mi on route 2/)).toBeInTheDocument()
    const row = screen.getByRole('row', { name: /High miles/ })
    expect(row).toHaveClass('is-deciding')
    expect(within(row).getAllByText('(best)')).toHaveLength(1)
  })

  it('flags simulated data even when only one place fell back to it', () => {
    render(<RouteResults plan={makePlan({ data_sources: { geocoding: 'here,mock', routing: 'here', weather: 'open_meteo' } })} selectedRouteId="r1" onSelectRoute={() => {}} />)
    expect(screen.getByText('Sample data')).toBeInTheDocument()
    expect(screen.getByText(/no live key for geocoding/)).toBeInTheDocument()
  })

  it('warns when no route is safe and selects routes from the table', () => {
    const onSelect = vi.fn()
    const blocked = makeRoute({ id: 'r2', rank: 2, recommended: false })
    render(<RouteResults plan={makePlan({ recommended_route_id: null, safe_route_available: false, routes: [makeRoute({ recommended: false }), blocked] })} selectedRouteId="r1" onSelectRoute={onSelect} />)
    expect(screen.getByText('No safe route right now')).toBeInTheDocument()
    expect(screen.getByText(/No route is recommended/)).toBeInTheDocument()
    fireEvent.click(within(screen.getByRole('table')).getAllByRole('button')[1])
    expect(onSelect).toHaveBeenCalledWith('r2')
  })
})
