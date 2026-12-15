import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Plus } from 'lucide-react'
import { describe, expect, it, vi } from 'vitest'

import { IconButton } from '../IconButton/IconButton'
import { Button } from './Button'

describe('Button', () => {
  it('renders a button with its text that is not a submit by default', () => {
    render(<Button>Guardar</Button>)

    expect(screen.getByRole('button', { name: 'Guardar' })).toHaveAttribute('type', 'button')
  })

  it('calls onClick', async () => {
    const onClick = vi.fn()
    render(<Button onClick={onClick}>Guardar</Button>)

    await userEvent.click(screen.getByRole('button', { name: 'Guardar' }))

    expect(onClick).toHaveBeenCalledOnce()
  })

  it('blocks clicks and announces the busy state while loading', async () => {
    const onClick = vi.fn()
    render(
      <Button loading onClick={onClick}>
        Guardar
      </Button>,
    )
    const button = screen.getByRole('button', { name: 'Guardar' })

    await userEvent.click(button)

    expect(button).toBeDisabled()
    expect(button).toHaveAttribute('aria-busy', 'true')
    expect(onClick).not.toHaveBeenCalled()
  })

  it('hides the decorative icon from assistive technology', () => {
    render(<Button icon={Plus}>Nueva reservación</Button>)

    expect(screen.getByRole('button', { name: 'Nueva reservación' }).querySelector('svg')).toHaveAttribute(
      'aria-hidden',
      'true',
    )
  })

  it('can be a submit button', () => {
    render(<Button type="submit">Entrar</Button>)

    expect(screen.getByRole('button', { name: 'Entrar' })).toHaveAttribute('type', 'submit')
  })
})

describe('IconButton', () => {
  it('is named by its label', async () => {
    const onClick = vi.fn()
    render(<IconButton icon={Plus} label="Agregar" onClick={onClick} />)

    await userEvent.click(screen.getByRole('button', { name: 'Agregar' }))

    expect(onClick).toHaveBeenCalledOnce()
  })
})
