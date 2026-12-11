import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { describe, expect, it, vi } from 'vitest'
import { jsonResponse } from '../../test/fixtures'
import type { PlaceValue } from './model'
import { PlaceInput } from './PlaceInput'

function Harness({ onValue }: { onValue: (v: PlaceValue) => void }) {
  const [v, setV] = useState<PlaceValue>({ text: '', picked: null })
  return (
    <PlaceInput
      label="Origin"
      value={v}
      onChange={(next) => {
        setV(next)
        onValue(next)
      }}
    />
  )
}

describe('PlaceInput', () => {
  it('suggests places after 3 characters and picks one with the keyboard', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse({
        items: [
          { label: 'Denver, CO, United States', lat: 39.74, lng: -104.99 },
          { label: 'Denton, TX, United States', lat: 33.21, lng: -97.13 },
        ],
        source: 'here',
        warnings: [],
      }),
    )
    vi.stubGlobal('fetch', fetchMock)
    const onValue = vi.fn()
    const user = userEvent.setup()
    render(<Harness onValue={onValue} />)

    const input = screen.getByRole('combobox', { name: 'Origin' })
    await user.type(input, 'de')
    expect(fetchMock).not.toHaveBeenCalled()
    await user.type(input, 'n')
    expect(await screen.findByRole('option', { name: /Denton/ })).toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(String(fetchMock.mock.calls[0][0])).toContain('q=den')

    await user.keyboard('{ArrowDown}{ArrowDown}{Enter}')
    expect(onValue).toHaveBeenLastCalledWith({
      text: 'Denton, TX, United States',
      picked: { label: 'Denton, TX, United States', lat: 33.21, lng: -97.13 },
    })
    expect(screen.queryByRole('option')).not.toBeInTheDocument()
    expect(screen.getByText(/Pinned at 33.210, -97.130/)).toBeInTheDocument()

    // Editing the text drops the pin.
    await user.type(input, 'x')
    expect(onValue).toHaveBeenLastCalledWith({ text: 'Denton, TX, United Statesx', picked: null })
  })

  it('keeps working as free text when suggestions fail', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('offline')))
    const user = userEvent.setup()
    render(<Harness onValue={() => {}} />)
    await user.type(screen.getByRole('combobox', { name: 'Origin' }), 'Denver')
    expect(await screen.findByText(/Suggestions unavailable/)).toBeInTheDocument()
  })
})
