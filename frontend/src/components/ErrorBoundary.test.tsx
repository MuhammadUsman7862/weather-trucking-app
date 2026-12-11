import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { ErrorBoundary } from './ErrorBoundary'

let explode = true
function Bomb() {
  if (explode) throw new Error('WebGL not supported')
  return <p>map ok</p>
}

describe('ErrorBoundary', () => {
  it('shows the fallback, and recovers on reset', () => {
    vi.spyOn(console, 'error').mockImplementation(() => {})
    render(
      <ErrorBoundary fallback={(e, reset) => <button onClick={reset}>{e.message}</button>}>
        <Bomb />
      </ErrorBoundary>,
    )
    explode = false
    fireEvent.click(screen.getByRole('button', { name: 'WebGL not supported' }))
    expect(screen.getByText('map ok')).toBeInTheDocument()
  })
})
