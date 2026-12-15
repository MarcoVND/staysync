import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { describe, expect, it } from 'vitest'

import { Button } from '../Button/Button'
import { Modal } from './Modal'

function ModalExample({ withDescription = true }: { withDescription?: boolean }) {
  const [open, setOpen] = useState(false)
  return (
    <>
      <Button
        onClick={() => {
          setOpen(true)
        }}
      >
        Cancelar reservación
      </Button>
      <Modal
        open={open}
        onOpenChange={setOpen}
        title="¿Cancelar la reservación?"
        description={withDescription ? 'Esta acción no se puede deshacer.' : undefined}
        footer={<Button variant="danger">Sí, cancelar</Button>}
      >
        <p>Huésped: Ana López</p>
      </Modal>
    </>
  )
}

describe('Modal', () => {
  it('is hidden until opened, then a labelled dialog with its description', async () => {
    render(<ModalExample />)
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Cancelar reservación' }))

    const dialog = screen.getByRole('dialog', { name: '¿Cancelar la reservación?' })
    expect(dialog).toHaveAccessibleDescription('Esta acción no se puede deshacer.')
    expect(screen.getByText('Huésped: Ana López')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Sí, cancelar' })).toBeInTheDocument()
  })

  it('closes with Escape and returns focus to the trigger', async () => {
    render(<ModalExample />)
    const trigger = screen.getByRole('button', { name: 'Cancelar reservación' })
    await userEvent.click(trigger)

    await userEvent.keyboard('{Escape}')

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    await waitFor(() => {
      expect(trigger).toHaveFocus()
    })
  })

  it('closes with the close button', async () => {
    render(<ModalExample withDescription={false} />)
    await userEvent.click(screen.getByRole('button', { name: 'Cancelar reservación' }))

    await userEvent.click(screen.getByRole('button', { name: 'Cerrar' }))

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })
})
