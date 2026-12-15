import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { describe, expect, it } from 'vitest'

import { DateRangePicker, type DateRange } from './DateRangePicker'

function ControlledRangePicker({ initial }: { initial?: DateRange }) {
  const [value, setValue] = useState<DateRange | undefined>(initial)
  return <DateRangePicker aria-label="Estancia" value={value} onChange={setValue} />
}

describe('DateRangePicker', () => {
  it('shows the placeholder when empty', () => {
    render(<ControlledRangePicker />)

    expect(screen.getByRole('button', { name: 'Estancia' })).toHaveTextContent('Selecciona las fechas')
  })

  it('picks check-in and check-out and closes when the range is complete', async () => {
    render(<ControlledRangePicker initial={{ from: new Date(2026, 2, 1), to: undefined }} />)
    const trigger = screen.getByRole('button', { name: 'Estancia' })

    await userEvent.click(trigger)
    await userEvent.click(screen.getByRole('button', { name: /10 de marzo/ }))

    expect(trigger).toHaveTextContent('1 mar 2026 – 10 mar 2026')
    expect(screen.queryByRole('grid')).not.toBeInTheDocument()
  })
})
