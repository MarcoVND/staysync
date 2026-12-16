import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import { Checkbox } from './Checkbox'

describe('Checkbox', () => {
  it('toggles from the label text and the keyboard', async () => {
    render(<Checkbox label="Incluye desayuno" />)
    const checkbox = screen.getByRole('checkbox', { name: 'Incluye desayuno' })

    await userEvent.click(screen.getByText('Incluye desayuno'))
    expect(checkbox).toBeChecked()

    checkbox.focus()
    await userEvent.keyboard(' ')
    expect(checkbox).not.toBeChecked()
  })

  it('can be disabled', () => {
    render(<Checkbox label="Incluye desayuno" disabled />)

    expect(screen.getByRole('checkbox', { name: 'Incluye desayuno' })).toBeDisabled()
  })
})
