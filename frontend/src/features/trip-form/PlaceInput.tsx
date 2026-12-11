import { forwardRef, useEffect, useId, useState, type KeyboardEvent } from 'react'
import { isAbortError } from '../../api/client'
import { suggestPlaces } from '../../api/endpoints'
import type { PickedPlace } from '../../api/types'
import { Spinner } from '../../components/Spinner'
import { useDebounced } from '../../lib/useDebounced'
import { PLACE_MAX_CHARS, PLACE_MIN_CHARS, type PlaceValue } from './model'

interface PlaceInputProps {
  label: string
  value: PlaceValue
  onChange: (v: PlaceValue) => void
  onBlur?: () => void
  error?: string
  disabled?: boolean
  placeholder?: string
  /** Bias suggestions toward this point (e.g. the origin, for the destination). */
  near?: { lat: number; lng: number }
}

/** The latest answer, tagged with the query it answers so a stale one reads as loading. */
type Answer = { key: string; items: PickedPlace[] | null }
type Suggest = { status: 'idle' } | { status: 'loading' } | { status: 'done'; items: PickedPlace[] } | { status: 'error' }

const DEBOUNCE_MS = 250

/** Text box with place autocomplete (WAI-ARIA combobox). Free text still works: the server geocodes it. */
export const PlaceInput = forwardRef<HTMLInputElement, PlaceInputProps>(function PlaceInput(
  { label, value, onChange, onBlur, error, disabled, placeholder, near },
  ref,
) {
  const id = useId()
  const listId = `${id}-list`
  const errorId = `${id}-error`
  const hintId = `${id}-hint`
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(-1)
  const [answer, setAnswer] = useState<Answer | null>(null)

  const query = value.picked ? '' : value.text.trim()
  const debounced = useDebounced(query, DEBOUNCE_MS)
  const nearKey = near ? `${near.lat.toFixed(2)},${near.lng.toFixed(2)}` : ''
  const requestKey = `${debounced}|${nearKey}`
  const wanted = debounced.length >= PLACE_MIN_CHARS

  useEffect(() => {
    if (!wanted) return
    const controller = new AbortController()
    suggestPlaces(debounced, { near, signal: controller.signal })
      .then((r) => {
        setAnswer({ key: requestKey, items: r.items })
        setActive(-1)
      })
      .catch((err) => {
        if (!isAbortError(err)) setAnswer({ key: requestKey, items: null })
      })
    return () => controller.abort()
    // `near` is covered by requestKey, so a new object with the same point does not refetch.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [requestKey, wanted])

  const suggest: Suggest = !wanted
    ? { status: 'idle' }
    : answer?.key !== requestKey
      ? { status: 'loading' }
      : answer.items
        ? { status: 'done', items: answer.items }
        : { status: 'error' }

  const items = suggest.status === 'done' ? suggest.items : []
  const showList = open && !value.picked && query.length >= PLACE_MIN_CHARS && suggest.status !== 'idle'

  function pick(item: PickedPlace) {
    onChange({ text: item.label, picked: item })
    setOpen(false)
    setActive(-1)
  }

  function onKeyDown(e: KeyboardEvent<HTMLInputElement>) {
    if (e.key === 'ArrowDown' && items.length) {
      e.preventDefault()
      setOpen(true)
      setActive((i) => (i + 1) % items.length)
    } else if (e.key === 'ArrowUp' && items.length) {
      e.preventDefault()
      setOpen(true)
      setActive((i) => (i <= 0 ? items.length - 1 : i - 1))
    } else if (e.key === 'Enter' && showList && active >= 0 && items[active]) {
      e.preventDefault()
      pick(items[active])
    } else if (e.key === 'Escape' && showList) {
      e.preventDefault()
      setOpen(false)
    }
  }

  const describedBy = [error ? errorId : null, hintId].filter(Boolean).join(' ')

  return (
    <div className={`field${error ? ' field--invalid' : ''}`}>
      <label htmlFor={id} className="field__label">
        {label}
      </label>
      <div className="combobox">
        <input
          ref={ref}
          id={id}
          type="text"
          className="input"
          role="combobox"
          aria-expanded={showList}
          aria-controls={listId}
          aria-autocomplete="list"
          aria-activedescendant={showList && active >= 0 ? `${listId}-${active}` : undefined}
          aria-invalid={!!error}
          aria-describedby={describedBy}
          autoComplete="off"
          spellCheck={false}
          maxLength={PLACE_MAX_CHARS}
          placeholder={placeholder}
          disabled={disabled}
          value={value.text}
          onChange={(e) => {
            onChange({ text: e.target.value, picked: null })
            setOpen(true)
          }}
          onFocus={() => setOpen(true)}
          onBlur={() => {
            // Let a click on an option land before closing.
            setTimeout(() => setOpen(false), 120)
            onBlur?.()
          }}
          onKeyDown={onKeyDown}
        />
        <span className="combobox__status" aria-hidden="true">
          {suggest.status === 'loading' && !value.picked ? <Spinner size={16} /> : value.picked ? '✓' : null}
        </span>
        <ul id={listId} role="listbox" className="combobox__list" hidden={!showList} aria-label={`${label} suggestions`}>
          {suggest.status === 'loading' && items.length === 0 && <li className="combobox__note">Searching…</li>}
          {suggest.status === 'error' && <li className="combobox__note">Suggestions unavailable. You can still type the full place.</li>}
          {suggest.status === 'done' && items.length === 0 && <li className="combobox__note">No matches. Try a city and state.</li>}
          {items.map((item, i) => (
            <li
              key={`${item.lat},${item.lng},${i}`}
              id={`${listId}-${i}`}
              role="option"
              aria-selected={i === active}
              className={`combobox__option${i === active ? ' is-active' : ''}`}
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => pick(item)}
            >
              {item.label}
            </li>
          ))}
        </ul>
      </div>
      <p id={hintId} className="field__hint">
        {value.picked
          ? `Pinned at ${value.picked.lat.toFixed(3)}, ${value.picked.lng.toFixed(3)}`
          : 'City, address or yard. Pick a suggestion for an exact point.'}
      </p>
      {error && (
        <p id={errorId} className="field__error">
          {error}
        </p>
      )}
    </div>
  )
})
