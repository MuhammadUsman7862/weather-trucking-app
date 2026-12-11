import { act, fireEvent, render, screen } from '@testing-library/react'
import { useState } from 'react'
import { describe, expect, it, vi } from 'vitest'
import { TimeSlider } from './TimeSlider'

function Harness({ onHour }: { onHour?: (h: number) => void }) {
  const [hour, setHour] = useState(0)
  const [playing, setPlaying] = useState(false)
  return (
    <TimeSlider
      hour={hour}
      maxHour={3}
      onChange={(h) => {
        setHour(h)
        onHour?.(h)
      }}
      playing={playing}
      onPlayingChange={setPlaying}
      label={`Hour ${hour}`}
    />
  )
}

describe('TimeSlider', () => {
  it('scrubs with the range input', () => {
    const onHour = vi.fn()
    render(<Harness onHour={onHour} />)
    fireEvent.change(screen.getByRole('slider'), { target: { value: '2' } })
    expect(onHour).toHaveBeenCalledWith(2)
    expect(screen.getByText('Hour 2')).toBeInTheDocument()
    expect(screen.getByText('+2 h')).toBeInTheDocument()
  })

  it('plays to the last hour and stops', () => {
    vi.useFakeTimers()
    render(<Harness />)
    fireEvent.click(screen.getByRole('button', { name: /play/i }))
    for (let i = 0; i < 5; i++) act(() => vi.advanceTimersByTime(500))
    expect(screen.getByText('Hour 3')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /play/i })).toBeInTheDocument()
    vi.useRealTimers()
  })
})
