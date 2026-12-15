import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { Card, CardHeader } from './Card'

describe('Card', () => {
  it('groups content under a heading and shows its actions', () => {
    render(
      <Card aria-labelledby="titulo">
        <CardHeader title="Resumen del día" description="Llegadas y salidas" actions={<button>Ver todo</button>} />
        <p>Contenido</p>
      </Card>,
    )

    expect(screen.getByRole('heading', { level: 2, name: 'Resumen del día' })).toBeInTheDocument()
    expect(screen.getByText('Llegadas y salidas')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Ver todo' })).toBeInTheDocument()
  })

  it('lets the heading level fit the page outline', () => {
    render(<CardHeader title="Detalle" headingLevel={3} />)

    expect(screen.getByRole('heading', { level: 3, name: 'Detalle' })).toBeInTheDocument()
  })
})
