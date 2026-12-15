import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { describe, expect, it } from 'vitest'

import { Component as LoginPage } from './LoginPage'

function renderAt(url: string) {
  render(
    <MemoryRouter initialEntries={[url]}>
      <LoginPage />
    </MemoryRouter>,
  )
}

describe('LoginPage (placeholder)', () => {
  it('explains that the session expired', () => {
    renderAt('/login?motivo=sesion-expirada')

    expect(screen.getByRole('alert')).toHaveTextContent('Tu sesión expiró')
  })

  it('explains that the hotel is suspended', () => {
    renderAt('/login?motivo=hotel-suspendido')

    expect(screen.getByRole('alert')).toHaveTextContent('Hotel suspendido, contacta a StaySync')
  })

  it('shows no message without a reason or with an unknown one', () => {
    renderAt('/login?motivo=otra-cosa')

    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })
})
