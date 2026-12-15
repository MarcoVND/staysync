import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { describe, expect, it, vi } from 'vitest'

import { CashShiftIndicator } from './CashShiftIndicator'
import { LocationSelector } from './LocationSelector'
import { NotificationBell } from './NotificationBell'
import { UserMenu } from './UserMenu'

const LOCATIONS = [
  { id: 1, name: 'Torre Norte' },
  { id: 2, name: 'Torre Sur' },
]

describe('LocationSelector', () => {
  it('renders nothing when the hotel has no location or only one', () => {
    const { container, rerender } = render(
      <LocationSelector locations={[]} selectedLocationId={null} onSelectLocation={vi.fn()} />,
    )
    expect(container).toBeEmptyDOMElement()

    rerender(
      <LocationSelector locations={[LOCATIONS[0]!]} selectedLocationId={1} onSelectLocation={vi.fn()} />,
    )
    expect(container).toBeEmptyDOMElement()
  })

  it('lets the user pick a location when there are several', async () => {
    const onSelectLocation = vi.fn()
    render(<LocationSelector locations={LOCATIONS} selectedLocationId={1} onSelectLocation={onSelectLocation} />)

    await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Locación' }), 'Torre Sur')

    expect(onSelectLocation).toHaveBeenCalledWith(2)
  })
})

describe('CashShiftIndicator', () => {
  it('shows since when the shift is open and the opening float, in the hotel time zone', () => {
    render(
      <CashShiftIndicator
        shift={{ openedAt: '2026-03-01T15:00:00Z', openingFloat: 1500 }}
        timeZone="America/Mexico_City"
        onOpenShift={vi.fn()}
      />,
    )

    expect(screen.getByText('Turno abierto desde 09:00 · fondo $1,500.00')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Abrir turno' })).not.toBeInTheDocument()
  })

  it('offers «Abrir turno» when there is no shift', async () => {
    const onOpenShift = vi.fn()
    render(<CashShiftIndicator shift={null} timeZone="America/Mexico_City" onOpenShift={onOpenShift} />)

    await userEvent.click(screen.getByRole('button', { name: 'Abrir turno' }))

    expect(onOpenShift).toHaveBeenCalledOnce()
  })
})

describe('NotificationBell', () => {
  it('has no badge at zero', () => {
    render(<NotificationBell unreadCount={0} />)

    expect(screen.getByRole('button', { name: 'Notificaciones' })).toBeInTheDocument()
    expect(screen.queryByText('0')).not.toBeInTheDocument()
  })

  it('puts the unread count in the badge and in the accessible name', () => {
    render(<NotificationBell unreadCount={3} />)

    expect(screen.getByRole('button', { name: 'Notificaciones, 3 sin leer' })).toHaveTextContent('3')
  })

  it('caps the visible count', () => {
    render(<NotificationBell unreadCount={250} />)

    expect(screen.getByRole('button')).toHaveTextContent('99+')
  })
})

describe('UserMenu', () => {
  it('shows the name and the role in Spanish and logs out', async () => {
    const onLogout = vi.fn()
    render(
      <MemoryRouter>
        <UserMenu fullName="Ana López" roleLabel="Gerente" onLogout={onLogout} />
      </MemoryRouter>,
    )

    await userEvent.click(screen.getByRole('button', { name: 'Menú de usuario, Ana López' }))

    expect(screen.getByText('Ana López')).toBeInTheDocument()
    expect(screen.getByText('Gerente')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('menuitem', { name: 'Cerrar sesión' }))
    expect(onLogout).toHaveBeenCalledOnce()
  })

  it('offers «Mi cuenta», linking to /mi-cuenta, right before «Cerrar sesión»', async () => {
    render(
      <MemoryRouter>
        <UserMenu fullName="Ana López" roleLabel="Gerente" onLogout={vi.fn()} />
      </MemoryRouter>,
    )

    await userEvent.click(screen.getByRole('button', { name: 'Menú de usuario, Ana López' }))

    const items = screen.getAllByRole('menuitem')
    expect(items.map((item) => item.textContent)).toEqual(['Mi cuenta', 'Cerrar sesión'])
    expect(items[0]).toHaveAttribute('href', '/mi-cuenta')
  })
})
