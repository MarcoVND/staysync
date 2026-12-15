import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import { Switch } from './Switch'

describe('Switch', () => {
  it('has the switch role and toggles', async () => {
    render(<Switch label="Habitación activa" />)
    const toggle = screen.getByRole('switch', { name: 'Habitación activa' })
    expect(toggle).not.toBeChecked()

    await userEvent.click(toggle)

    expect(toggle).toBeChecked()
  })
})
