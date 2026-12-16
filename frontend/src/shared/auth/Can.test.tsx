import { render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'

import { Can } from './Can'
import { hotelSessionStore, type HotelUser } from './hotel-session'

function open(role: HotelUser['role']) {
  hotelSessionStore.setSession({
    accessToken: 't',
    user: {
      id: 1, full_name: 'A', email: 'a@h.mx', role, location_id: null, location: null,
      hotel_name: 'H', hotel_timezone: 'America/Mexico_City', home_module: 'x', modules: [],
    },
  })
}

describe('Can', () => {
  afterEach(() => {
    hotelSessionStore.clear()
  })

  it('renders its children only for roles that can use the module', () => {
    open('manager')
    render(<Can module="reports"><button>Exportar</button></Can>)

    expect(screen.getByRole('button', { name: 'Exportar' })).toBeInTheDocument()
  })

  it('hides them (or shows the fallback) for the others', () => {
    open('receptionist')
    render(<Can module="reports" fallback={<p>Solo gerente</p>}><button>Exportar</button></Can>)

    expect(screen.queryByRole('button', { name: 'Exportar' })).not.toBeInTheDocument()
    expect(screen.getByText('Solo gerente')).toBeInTheDocument()
  })

  it('renders nothing without a session', () => {
    render(<Can module="housekeeping"><button>Ver</button></Can>)

    expect(screen.queryByRole('button')).not.toBeInTheDocument()
  })
})
