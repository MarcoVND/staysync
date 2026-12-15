import { zodResolver } from '@hookform/resolvers/zod'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useForm } from 'react-hook-form'
import { describe, expect, it, vi } from 'vitest'
import { z } from 'zod'

import { Button } from '../Button/Button'
import { TextField } from '../TextField/TextField'
import { FormField } from './FormField'

describe('FormField', () => {
  it('connects the label, the help text and the control', () => {
    render(
      <FormField label="Correo" help="Usa el correo del hotel">
        <TextField />
      </FormField>,
    )

    const input = screen.getByLabelText('Correo')
    expect(input).toHaveAccessibleDescription('Usa el correo del hotel')
    expect(input).not.toBeInvalid()
  })

  it('marks the control invalid and announces the error', () => {
    render(
      <FormField label="Correo" error="Ingresa un correo válido">
        <TextField />
      </FormField>,
    )

    expect(screen.getByLabelText('Correo')).toBeInvalid()
    expect(screen.getByRole('alert')).toHaveTextContent('Ingresa un correo válido')
    expect(screen.getByLabelText('Correo')).toHaveAccessibleDescription('Ingresa un correo válido')
  })

  it('flags required fields without relying on the asterisk', () => {
    render(
      <FormField label="Nombre" required>
        <TextField />
      </FormField>,
    )

    expect(screen.getByLabelText(/Nombre/)).toBeRequired()
  })

  it('works with React Hook Form and a Zod schema', async () => {
    const schema = z.object({ email: z.email('Ingresa un correo válido') })
    const onValid = vi.fn()

    function Form() {
      const {
        register,
        handleSubmit,
        formState: { errors },
      } = useForm<{ email: string }>({ resolver: zodResolver(schema) })
      return (
        <form onSubmit={(event) => void handleSubmit(onValid)(event)}>
          <FormField label="Correo" error={errors.email?.message}>
            <TextField {...register('email')} />
          </FormField>
          <Button type="submit">Enviar</Button>
        </form>
      )
    }
    render(<Form />)

    await userEvent.type(screen.getByLabelText('Correo'), 'no-es-correo')
    await userEvent.click(screen.getByRole('button', { name: 'Enviar' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Ingresa un correo válido')
    expect(screen.getByLabelText('Correo')).toBeInvalid()
    expect(onValid).not.toHaveBeenCalled()

    await userEvent.clear(screen.getByLabelText('Correo'))
    await userEvent.type(screen.getByLabelText('Correo'), 'ana@hotel.mx')
    await userEvent.click(screen.getByRole('button', { name: 'Enviar' }))

    expect(onValid).toHaveBeenCalledOnce()
  })
})
