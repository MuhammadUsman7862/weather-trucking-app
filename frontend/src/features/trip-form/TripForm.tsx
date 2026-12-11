import { useEffect, useRef, useState, type FormEvent } from 'react'
import { ApiRequestError } from '../../api/client'
import type { PickedPlace, TripPlanRequest } from '../../api/types'
import { ErrorBanner } from '../../components/ErrorBanner'
import { Spinner } from '../../components/Spinner'
import { nextQuarterHour, toLocalInputValue } from '../../lib/datetime'
import { IntervalSelector } from './IntervalSelector'
import {
  DEFAULT_INTERVAL,
  emptyPlace,
  FIELD_ORDER,
  fieldFromServer,
  MAX_LOAD_LB,
  toRequest,
  type FieldErrors,
  type FieldName,
  type TripFormValues,
} from './model'
import { PlaceInput } from './PlaceInput'
import type { PlanState } from './useTripPlan'
import { validate } from './validation'

interface TripFormProps {
  state: PlanState
  onSubmit: (req: TripPlanRequest) => void
  onCancel: () => void
  onDismissError: () => void
  initialValues?: Partial<TripFormValues>
  /** Injected for tests. */
  now?: () => Date
}

const LOADING_STEPS = [
  'Finding places…',
  'Building truck routes…',
  'Checking forecasts along each route…',
  'Ranking routes by risk…',
]

export function TripForm({ state, onSubmit, onCancel, onDismissError, initialValues, now = () => new Date() }: TripFormProps) {
  const [values, setValues] = useState<TripFormValues>(() => ({
    origin: emptyPlace(),
    destination: emptyPlace(),
    departureLocal: toLocalInputValue(nextQuarterHour(now())),
    loadWeightLb: '',
    intervalMi: DEFAULT_INTERVAL,
    ...initialValues,
  }))
  const [touched, setTouched] = useState<Partial<Record<FieldName, boolean>>>({})
  const [submitted, setSubmitted] = useState(false)
  // The plan error the driver has since edited the offending field for, so it stops showing inline.
  const [clearedError, setClearedError] = useState<unknown>(null)

  const refs = {
    origin: useRef<HTMLInputElement>(null),
    destination: useRef<HTMLInputElement>(null),
    departureLocal: useRef<HTMLInputElement>(null),
    loadWeightLb: useRef<HTMLInputElement>(null),
    intervalMi: useRef<HTMLInputElement>(null),
  }

  const loading = state.status === 'loading'
  const clientErrors = validate(values, now())
  const serverError = serverFieldError(state)
  const serverErrors: FieldErrors =
    serverError && serverError.error !== clearedError && serverError.inline ? { [serverError.field]: serverError.message } : {}
  const visible = (f: FieldName) => (submitted || touched[f] ? clientErrors[f] : undefined) ?? serverErrors[f]

  // A server error tied to a field is shown on that field too, and focuses it.
  const focusField = serverError?.field
  useEffect(() => {
    if (focusField) refs[focusField].current?.focus()
    // refs are stable; refocus on each new error.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [focusField, state])

  function update<K extends keyof TripFormValues>(key: K, v: TripFormValues[K]) {
    setValues((prev) => ({ ...prev, [key]: v }))
    if (serverError?.field === key) setClearedError(serverError.error)
  }

  function blur(f: FieldName) {
    setTouched((t) => (t[f] ? t : { ...t, [f]: true }))
  }

  function submitValues(v: TripFormValues) {
    setSubmitted(true)
    const errs = validate(v, now())
    const first = FIELD_ORDER.find((f) => errs[f])
    if (first) {
      refs[first].current?.focus()
      return
    }
    onSubmit(toRequest(v))
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault()
    if (!loading) submitValues(values)
  }

  function pickCandidate(field: 'origin' | 'destination', place: PickedPlace) {
    const next = { ...values, [field]: { text: place.label, picked: place } }
    setValues(next)
    submitValues(next)
  }

  const errorCount = submitted ? FIELD_ORDER.filter((f) => clientErrors[f]).length : 0

  return (
    <form className="trip-form" onSubmit={handleSubmit} noValidate aria-busy={loading}>
      <div className="trip-form__places">
        <PlaceInput
          ref={refs.origin}
          label="Origin"
          placeholder="e.g. Denver, CO"
          value={values.origin}
          onChange={(v) => update('origin', v)}
          onBlur={() => blur('origin')}
          error={visible('origin')}
          disabled={loading}
        />
        <button
          type="button"
          className="swap-btn"
          aria-label="Swap origin and destination"
          title="Swap origin and destination"
          disabled={loading}
          onClick={() => setValues((v) => ({ ...v, origin: v.destination, destination: v.origin }))}
        >
          ⇅
        </button>
        <PlaceInput
          ref={refs.destination}
          label="Destination"
          placeholder="e.g. Chicago, IL"
          value={values.destination}
          onChange={(v) => update('destination', v)}
          onBlur={() => blur('destination')}
          error={visible('destination')}
          disabled={loading}
          near={values.origin.picked ?? undefined}
        />
      </div>

      <div className="trip-form__row">
        <div className={`field${visible('departureLocal') ? ' field--invalid' : ''}`}>
          <label htmlFor="departure" className="field__label">
            Departure
          </label>
          <input
            ref={refs.departureLocal}
            id="departure"
            type="datetime-local"
            className="input"
            value={values.departureLocal}
            onChange={(e) => update('departureLocal', e.target.value)}
            onBlur={() => blur('departureLocal')}
            aria-invalid={!!visible('departureLocal')}
            aria-describedby="departure-hint departure-error"
            disabled={loading}
          />
          <p id="departure-hint" className="field__hint">
            Local time at the origin.{' '}
            <button
              type="button"
              className="link-btn"
              disabled={loading}
              onClick={() => update('departureLocal', toLocalInputValue(nextQuarterHour(now())))}
            >
              Leave now
            </button>
          </p>
          {visible('departureLocal') && (
            <p id="departure-error" className="field__error">
              {visible('departureLocal')}
            </p>
          )}
        </div>

        <div className={`field${visible('loadWeightLb') ? ' field--invalid' : ''}`}>
          <label htmlFor="load" className="field__label">
            Load weight
          </label>
          <div className="input-affix">
            <input
              ref={refs.loadWeightLb}
              id="load"
              type="text"
              inputMode="numeric"
              autoComplete="off"
              className="input"
              placeholder="42,000"
              value={values.loadWeightLb}
              onChange={(e) => update('loadWeightLb', e.target.value)}
              onBlur={() => blur('loadWeightLb')}
              aria-invalid={!!visible('loadWeightLb')}
              aria-describedby="load-hint load-error"
              disabled={loading}
            />
            <span className="input-affix__suffix" aria-hidden="true">
              lb
            </span>
          </div>
          <p id="load-hint" className="field__hint">
            Cargo only, 0 to {MAX_LOAD_LB.toLocaleString('en-US')} lb.
          </p>
          {visible('loadWeightLb') && (
            <p id="load-error" className="field__error">
              {visible('loadWeightLb')}
            </p>
          )}
        </div>
      </div>

      <IntervalSelector
        value={values.intervalMi}
        onChange={(v) => update('intervalMi', v)}
        disabled={loading}
        error={visible('intervalMi')}
      />

      {errorCount > 0 && (
        <p className="visually-hidden" role="status">
          {errorCount === 1 ? '1 field needs attention.' : `${errorCount} fields need attention.`}
        </p>
      )}

      {state.status === 'error' && (
        <ErrorBanner
          key={state.at}
          error={state.error}
          onRetry={() => onSubmit(state.request)}
          onDismiss={onDismissError}
          onPickCandidate={pickCandidate}
        />
      )}

      <div className="trip-form__actions">
        {loading ? (
          <>
            <button type="submit" className="btn btn--primary btn--block" disabled>
              <Spinner size={18} />
              <LoadingStep startedAt={state.startedAt} />
            </button>
            <button type="button" className="btn btn--secondary" onClick={onCancel}>
              Cancel
            </button>
          </>
        ) : (
          <button type="submit" className="btn btn--primary btn--block">
            Plan routes
          </button>
        )}
      </div>
    </form>
  )
}

function serverFieldError(state: PlanState) {
  if (state.status !== 'error' || !(state.error instanceof ApiRequestError)) return null
  const field = fieldFromServer(state.error.field)
  if (!field) return null
  // An ambiguous place is answered by the candidate list in the banner, not an inline message.
  return { field, message: state.error.message, error: state.error, inline: state.error.code !== 'geocode_ambiguous' }
}

/** Cycles through plausible stages so a 5–20 s plan doesn't look frozen. */
function LoadingStep({ startedAt }: { startedAt: number }) {
  const [elapsed, setElapsed] = useState(() => Date.now() - startedAt)
  useEffect(() => {
    const id = setInterval(() => setElapsed(Date.now() - startedAt), 500)
    return () => clearInterval(id)
  }, [startedAt])
  const step = Math.min(LOADING_STEPS.length - 1, Math.floor(elapsed / 2500))
  return (
    <span role="status" aria-live="polite">
      {LOADING_STEPS[step]}
    </span>
  )
}
