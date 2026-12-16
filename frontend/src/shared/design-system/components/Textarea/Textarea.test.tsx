import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { FormField } from '../FormField/FormField'
import { Textarea } from './Textarea'

describe('Textarea', () => {
  it('is a multi-line textbox that reports what the user types', async () => {
    const onChange = vi.fn()
    render(<Textarea aria-label="Descripción" onChange={onChange} />)

    await userEvent.type(screen.getByRole('textbox', { name: 'Descripción' }), 'Vista al mar')

    expect(onChange).toHaveBeenCalledTimes('Vista al mar'.length)
    expect(screen.getByRole('textbox', { name: 'Descripción' })).toHaveValue('Vista al mar')
  })

  it('is wired to its FormField: label, help and error', () => {
    render(
      <FormField label="Descripción" help="Opcional" error="Demasiado larga">
        <Textarea />
      </FormField>,
    )

    const field = screen.getByLabelText('Descripción')
    expect(field.tagName).toBe('TEXTAREA')
    expect(field).toBeInvalid()
    expect(field).toHaveAccessibleDescription('Opcional Demasiado larga')
  })

  it('can be disabled', () => {
    render(<Textarea aria-label="Notas" disabled />)

    expect(screen.getByLabelText('Notas')).toBeDisabled()
  })
})
