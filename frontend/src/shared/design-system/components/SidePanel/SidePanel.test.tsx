import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { SidePanel } from './SidePanel'

describe('SidePanel', () => {
  it('renders a labelled dialog with its content and footer when open', () => {
    render(
      <SidePanel
        open
        onOpenChange={vi.fn()}
        title="Detalle de la reservación"
        footer={<button>Guardar</button>}
      >
        <p>Habitación 101</p>
      </SidePanel>,
    )

    expect(screen.getByRole('dialog', { name: 'Detalle de la reservación' })).toBeInTheDocument()
    expect(screen.getByText('Habitación 101')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Guardar' })).toBeInTheDocument()
  })

  it('asks to close with Escape and with the close button', async () => {
    const onOpenChange = vi.fn()
    render(
      <SidePanel open onOpenChange={onOpenChange} title="Detalle">
        Contenido
      </SidePanel>,
    )

    await userEvent.keyboard('{Escape}')
    await userEvent.click(screen.getByRole('button', { name: 'Cerrar' }))

    expect(onOpenChange).toHaveBeenCalledTimes(2)
    expect(onOpenChange).toHaveBeenCalledWith(false)
  })
})
