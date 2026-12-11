import type { IntervalMi } from '../../api/types'
import { INTERVAL_OPTIONS } from './model'

interface Props {
  value: IntervalMi
  onChange: (v: IntervalMi) => void
  disabled?: boolean
  error?: string
}

/** Segmented control for the checkpoint interval; a native radio group, so arrow keys work. */
export function IntervalSelector({ value, onChange, disabled, error }: Props) {
  return (
    <fieldset className={`field segmented-field${error ? ' field--invalid' : ''}`} disabled={disabled}>
      <legend className="field__label">Weather checkpoint every</legend>
      <div className="segmented">
        {INTERVAL_OPTIONS.map((mi) => (
          <label key={mi} className={`segmented__option${value === mi ? ' is-selected' : ''}`}>
            <input type="radio" name="interval_mi" value={mi} checked={value === mi} onChange={() => onChange(mi)} />
            <span>{mi} mi</span>
          </label>
        ))}
      </div>
      <p className="field__hint">Shorter intervals catch more local weather; 50 mi suits long hauls.</p>
      {error && <p className="field__error">{error}</p>}
    </fieldset>
  )
}
