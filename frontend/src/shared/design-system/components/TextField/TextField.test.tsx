import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { TextField } from './TextField'

describe('TextField', () => {
  it('is a textbox that reports what the user types', async () => {
    const onChange = vi.fn()
    render(<TextField aria-label="Nombre" onChange={onChange} />)

    await userEvent.type(screen.getByRole('textbox', { name: 'Nombre' }), 'Ana')

    expect(onChange).toHaveBeenCalledTimes(3)
    expect(screen.getByRole('textbox', { name: 'Nombre' })).toHaveValue('Ana')
  })

  it('supports other input types and can be disabled', () => {
    render(<TextField aria-label="Contraseña" type="password" disabled />)

    expect(screen.getByLabelText('Contraseña')).toHaveAttribute('type', 'password')
    expect(screen.getByLabelText('Contraseña')).toBeDisabled()
  })
})
