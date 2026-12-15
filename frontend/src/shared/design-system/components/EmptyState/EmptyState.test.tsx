import { render, screen } from '@testing-library/react'
import { Inbox } from 'lucide-react'
import { describe, expect, it } from 'vitest'

import { EmptyState } from './EmptyState'

describe('EmptyState', () => {
  it('explains the situation and offers the next step', () => {
    render(
      <EmptyState
        icon={Inbox}
        title="Sin reservaciones"
        description="Aún no hay reservaciones para estas fechas."
        action={<button>Nueva reservación</button>}
      />,
    )

    expect(screen.getByRole('heading', { name: 'Sin reservaciones' })).toBeInTheDocument()
    expect(screen.getByText('Aún no hay reservaciones para estas fechas.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Nueva reservación' })).toBeInTheDocument()
  })
})
