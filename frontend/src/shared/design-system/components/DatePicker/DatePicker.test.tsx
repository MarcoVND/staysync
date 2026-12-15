import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { describe, expect, it, vi } from 'vitest'

import { FormField } from '../FormField/FormField'
import { DatePicker } from './DatePicker'

function ControlledPicker({ initial }: { initial?: Date }) {
  const [value, setValue] = useState<Date | undefined>(initial)
  return (
    <FormField label="Fecha de llegada">
      <DatePicker value={value} onChange={setValue} />
    </FormField>
  )
}

describe('DatePicker', () => {
  it('shows the placeholder and is named by its field label', () => {
    render(<ControlledPicker />)

    expect(screen.getByRole('button', { name: /Fecha de llegada/ })).toHaveTextContent(
      'Selecciona una fecha',
    )
  })

  it('opens a Spanish calendar, picks a day and closes', async () => {
    render(<ControlledPicker initial={new Date(2026, 2, 10)} />)
    const trigger = screen.getByRole('button', { name: /Fecha de llegada/ })
    expect(trigger).toHaveTextContent('10 mar 2026')

    await userEvent.click(trigger)
    expect(screen.getByText('marzo 2026')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /15 de marzo/ }))

    expect(trigger).toHaveTextContent('15 mar 2026')
    expect(screen.queryByRole('grid')).not.toBeInTheDocument()
  })

  it('reports the picked date', async () => {
    const onChange = vi.fn()
    render(<DatePicker aria-label="Fecha" value={new Date(2026, 2, 10)} onChange={onChange} />)

    await userEvent.click(screen.getByRole('button', { name: 'Fecha' }))
    await userEvent.click(screen.getByRole('button', { name: /20 de marzo/ }))

    expect(onChange).toHaveBeenCalledWith(new Date(2026, 2, 20))
  })
})
