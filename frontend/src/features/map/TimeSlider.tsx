import { memo, useEffect } from 'react'

interface Props {
  hour: number
  maxHour: number
  onChange: (hour: number) => void
  playing: boolean
  onPlayingChange: (playing: boolean) => void
  label: string
  detail?: string
  /** Hour the selected route arrives, marked on the track. */
  arrivalHour?: number
  disabled?: boolean
}

const PLAY_STEP_MS = 450

/** 0–48 h scrubber. A native range input: keyboard, touch and screen readers work out of the box. */
export const TimeSlider = memo(function TimeSlider({
  hour,
  maxHour,
  onChange,
  playing,
  onPlayingChange,
  label,
  detail,
  arrivalHour,
  disabled,
}: Props) {
  useEffect(() => {
    if (!playing) return
    const id = setTimeout(() => {
      if (hour >= maxHour) onPlayingChange(false)
      else onChange(hour + 1)
    }, PLAY_STEP_MS)
    return () => clearTimeout(id)
  }, [playing, hour, maxHour, onChange, onPlayingChange])

  const arrivalPct = arrivalHour != null && arrivalHour <= maxHour ? (arrivalHour / maxHour) * 100 : null

  return (
    <div className="time-slider">
      <button
        type="button"
        className="time-slider__play"
        onClick={() => {
          if (!playing && hour >= maxHour) onChange(0)
          onPlayingChange(!playing)
        }}
        aria-label={playing ? 'Pause forecast animation' : 'Play forecast animation'}
        disabled={disabled}
      >
        {playing ? '❚❚' : '▶'}
      </button>
      <div className="time-slider__body">
        <div className="time-slider__labels">
          <output htmlFor="forecast-hour" className="time-slider__time" aria-live="off">
            {label}
          </output>
          <span className="time-slider__offset">+{hour} h</span>
        </div>
        <div className="time-slider__track">
          <input
            id="forecast-hour"
            type="range"
            min={0}
            max={maxHour}
            step={1}
            value={hour}
            disabled={disabled}
            aria-label="Forecast hour after departure"
            aria-valuetext={`${label}, ${hour} hours after departure`}
            onChange={(e) => {
              onPlayingChange(false)
              onChange(Number(e.target.value))
            }}
          />
          {arrivalPct !== null && (
            <span className="time-slider__arrival" style={{ left: `${arrivalPct}%` }} title="Arrival on the selected route" />
          )}
        </div>
        {detail && <p className="time-slider__detail">{detail}</p>}
      </div>
    </div>
  )
})
