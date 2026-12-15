import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { FormField } from '../FormField/FormField'
import { Select } from './Select'

const OPTIONS = [
  { value: 'north', label: 'Torre Norte' },
  { value: 'south', label: 'Torre Sur' },
]

describe('Select', () => {
  it('is a combobox named by its FormField label with every option', () => {
    render(
      <FormField label="Locación">
        <Select options={OPTIONS} />
      </FormField>,
    )

    expect(screen.getByRole('combobox', { name: 'Locación' })).toBeInTheDocument()
    expect(screen.getAllByRole('option').map((option) => option.textContent)).toEqual([
      'Torre Norte',
      'Torre Sur',
    ])
  })

  it('starts on the placeholder and reports the chosen value', async () => {
    const onChange = vi.fn()
    render(
      <Select
        aria-label="Locación"
        options={OPTIONS}
        placeholder="Selecciona una locación"
        onChange={onChange}
      />,
    )
    const select = screen.getByRole('combobox', { name: 'Locación' })
    expect(select).toHaveDisplayValue('Selecciona una locación')

    await userEvent.selectOptions(select, 'south')

    expect(select).toHaveValue('south')
    expect(onChange).toHaveBeenCalledOnce()
  })
})
