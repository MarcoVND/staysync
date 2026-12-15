import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { PageHeader } from './PageHeader'

describe('PageHeader', () => {
  it('renders the h1, the description and the actions', () => {
    render(<PageHeader title="Reservaciones" description="Consulta y administra" actions={<button>Nueva</button>} />)

    expect(screen.getByRole('heading', { level: 1, name: 'Reservaciones' })).toBeInTheDocument()
    expect(screen.getByText('Consulta y administra')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Nueva' })).toBeInTheDocument()
  })
})
