import { useEffect, useState } from 'react'
import { describeError } from '../api/errors'
import type { PickedPlace } from '../api/types'
import { Banner } from './Banner'

interface ErrorBannerProps {
  error: unknown
  onRetry?: () => void
  onDismiss?: () => void
  /** For geocode_ambiguous: called with the match the driver picks. */
  onPickCandidate?: (field: 'origin' | 'destination', place: PickedPlace) => void
}

export function ErrorBanner({ error, onRetry, onDismiss, onPickCandidate }: ErrorBannerProps) {
  const view = describeError(error)
  const wait = useCountdown(view.retryAfterS)
  const placeField = view.field?.startsWith('origin') ? 'origin' : view.field?.startsWith('destination') ? 'destination' : null

  return (
    <Banner
      tone="error"
      title={view.title}
      onDismiss={onDismiss}
      actions={
        <>
          {view.candidates && placeField && onPickCandidate && (
            <ul className="candidate-list" aria-label={`Matches for ${placeField}`}>
              {view.candidates.map((c) => (
                <li key={`${c.lat},${c.lng}`}>
                  <button type="button" className="btn btn--ghost" onClick={() => onPickCandidate(placeField, c)}>
                    {c.label}
                  </button>
                </li>
              ))}
            </ul>
          )}
          {view.retryable && onRetry && (
            <button type="button" className="btn btn--secondary" onClick={onRetry} disabled={wait > 0}>
              {wait > 0 ? `Try again in ${wait > 90 ? `${Math.ceil(wait / 60)} min` : `${wait}s`}` : 'Try again'}
            </button>
          )}
        </>
      }
    >
      <p>{view.message}</p>
    </Banner>
  )
}

/** Seconds left until `seconds` from when this error first rendered. */
function useCountdown(seconds: number | undefined): number {
  const [deadline] = useState(() => Date.now() + (seconds ?? 0) * 1000)
  const [now, setNow] = useState(() => Date.now())
  const left = Math.max(0, Math.ceil((deadline - now) / 1000))
  useEffect(() => {
    if (left <= 0) return
    const id = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(id)
  }, [left])
  return left
}
