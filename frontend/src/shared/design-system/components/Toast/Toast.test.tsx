import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import { ToastProvider } from './ToastProvider'
import { useToast } from './toast-context'

function Trigger() {
  const { notify } = useToast()
  return (
    <>
      <button
        onClick={() => {
          notify({ title: 'Reservación guardada', description: 'Folio 1024', tone: 'success' })
        }}
      >
        Guardar
      </button>
      <button
        onClick={() => {
          notify({ title: 'No se pudo guardar', tone: 'danger' })
        }}
      >
        Fallar
      </button>
    </>
  )
}

function renderWithProvider() {
  render(
    <ToastProvider>
      <Trigger />
    </ToastProvider>,
  )
}

describe('Toast', () => {
  it('shows the notification title and description', async () => {
    renderWithProvider()

    await userEvent.click(screen.getByRole('button', { name: 'Guardar' }))

    const toast = await screen.findByText('Reservación guardada')
    expect(toast).toBeVisible()
    expect(screen.getByText('Folio 1024')).toBeVisible()
  })

  it('lives in a labelled region and can be dismissed', async () => {
    renderWithProvider()
    await userEvent.click(screen.getByRole('button', { name: 'Fallar' }))
    expect(await screen.findByText('No se pudo guardar')).toBeInTheDocument()
    expect(screen.getByLabelText('Avisos (F8)')).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Cerrar aviso' }))

    expect(screen.queryByText('No se pudo guardar')).not.toBeInTheDocument()
  })

  it('explains the misuse of the hook outside the provider', () => {
    expect(() => render(<Trigger />)).toThrow('useToast must be used inside <ToastProvider>.')
  })
})
