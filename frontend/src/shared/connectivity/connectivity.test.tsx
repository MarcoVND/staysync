import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Pencil } from 'lucide-react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { Button } from '../design-system/components/Button/Button'
import { IconButton } from '../design-system/components/IconButton/IconButton'
import { OfflineBanner } from './OfflineBanner'

function setOnline(online: boolean) {
  vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(online)
  act(() => {
    window.dispatchEvent(new Event(online ? 'online' : 'offline'))
  })
}

describe('connectivity', () => {
  beforeEach(() => {
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(true)
  })
  afterEach(() => {
    vi.restoreAllMocks()
  })

  describe('OfflineBanner', () => {
    it('shows nothing with internet', () => {
      render(<OfflineBanner />)

      expect(screen.queryByRole('status')).not.toBeInTheDocument()
    })

    it('shows the fixed notice as soon as the browser goes offline and hides it when it is back', () => {
      render(<OfflineBanner />)

      setOnline(false)
      expect(screen.getByRole('status')).toHaveTextContent(
        'Sin conexión: no se pueden hacer cambios',
      )

      setOnline(true)
      expect(screen.queryByRole('status')).not.toBeInTheDocument()
    })

    it('shows the notice when the page opens without internet', () => {
      vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false)

      render(<OfflineBanner />)

      expect(screen.getByRole('status')).toHaveTextContent('Sin conexión')
    })
  })

  describe('buttons that save', () => {
    it('disables a submit button without internet and enables it again', async () => {
      const onSubmit = vi.fn((event: React.SyntheticEvent) => {
        event.preventDefault()
      })
      render(
        <form onSubmit={onSubmit}>
          <Button type="submit">Guardar</Button>
        </form>,
      )
      const save = screen.getByRole('button', { name: 'Guardar' })
      expect(save).toBeEnabled()

      setOnline(false)
      expect(save).toBeDisabled()
      expect(save).toHaveAttribute('title', 'Sin conexión: no se pueden hacer cambios')
      await userEvent.click(save)
      expect(onSubmit).not.toHaveBeenCalled()

      setOnline(true)
      expect(save).toBeEnabled()
      await userEvent.click(save)
      expect(onSubmit).toHaveBeenCalledOnce()
    })

    it('disables a button marked as saving even if it is not a submit', () => {
      render(<Button requiresConnection>Confirmar</Button>)

      setOnline(false)

      expect(screen.getByRole('button', { name: 'Confirmar' })).toBeDisabled()
    })

    it('leaves the other buttons alone', () => {
      render(
        <>
          <Button>Cancelar</Button>
          <Button type="submit" requiresConnection={false}>
            Entrar
          </Button>
          <IconButton icon={Pencil} label="Editar" />
        </>,
      )

      setOnline(false)

      expect(screen.getByRole('button', { name: 'Cancelar' })).toBeEnabled()
      expect(screen.getByRole('button', { name: 'Entrar' })).toBeEnabled()
      expect(screen.getByRole('button', { name: 'Editar' })).toBeEnabled()
    })

    it('disables an icon button that saves', () => {
      render(<IconButton icon={Pencil} label="Reactivar" requiresConnection />)

      setOnline(false)

      expect(screen.getByRole('button', { name: 'Reactivar' })).toBeDisabled()
    })
  })
})
