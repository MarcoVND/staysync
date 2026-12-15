import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import {
  RESERVATION_STATUS_APPEARANCE,
  RESERVATION_STATUSES,
  ROOM_STATUS_APPEARANCE,
  ROOM_STATUSES,
  USER_STATUS_APPEARANCE,
  USER_STATUSES,
} from '../../status/status-map'
import { StatusBadge } from './StatusBadge'

describe('StatusBadge', () => {
  it.each(ROOM_STATUSES)('shows the Spanish label of the room status %s', (status) => {
    render(<StatusBadge kind="room" status={status} />)

    expect(screen.getByText(ROOM_STATUS_APPEARANCE[status].label)).toBeVisible()
  })

  it.each(RESERVATION_STATUSES)('shows the Spanish label of the reservation status %s', (status) => {
    render(<StatusBadge kind="reservation" status={status} />)

    expect(screen.getByText(RESERVATION_STATUS_APPEARANCE[status].label)).toBeVisible()
  })

  it.each(USER_STATUSES)('shows the Spanish label of the user status %s', (status) => {
    render(<StatusBadge kind="user" status={status} />)

    expect(screen.getByText(USER_STATUS_APPEARANCE[status].label)).toBeVisible()
  })

  it('uses the labels the product defines', () => {
    expect(Object.values(ROOM_STATUS_APPEARANCE).map(({ label }) => label)).toEqual([
      'Disponible',
      'Ocupada',
      'Sucia',
      'En limpieza',
      'Fuera de servicio',
    ])
    expect(Object.values(USER_STATUS_APPEARANCE).map(({ label }) => label)).toEqual([
      'Activo',
      'Inactivo',
      'Pendiente de activar',
    ])
    expect(Object.values(RESERVATION_STATUS_APPEARANCE).map(({ label }) => label)).toEqual([
      'Pendiente de anticipo',
      'Confirmada',
      'En estancia',
      'Finalizada',
      'Cancelada',
      'No-show',
    ])
  })

  it('takes its colors from the status tokens', () => {
    render(<StatusBadge kind="room" status="dirty" />)

    expect(screen.getByText('Sucia')).toHaveStyle({ '--badge-bg': 'var(--status-room-dirty-bg)' })
  })
})
