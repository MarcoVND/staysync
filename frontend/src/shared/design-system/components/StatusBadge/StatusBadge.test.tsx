import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import {
  EMAIL_STATUS_APPEARANCE,
  LOCATION_STATUS_APPEARANCE,
  RESERVATION_STATUS_APPEARANCE,
  RESERVATION_STATUSES,
  ROOM_STATUS_APPEARANCE,
  ROOM_STATUSES,
  ROOM_TYPE_STATUS_APPEARANCE,
  USER_STATUS_APPEARANCE,
  USER_STATUSES,
} from '../../status/status-map'
import { StatusBadge } from './StatusBadge'

describe('StatusBadge', () => {
  it.each(['queued', 'sent', 'failed'] as const)('shows the Spanish label of the email status %s', (status) => {
    render(<StatusBadge kind="email" status={status} />)

    expect(screen.getByText(EMAIL_STATUS_APPEARANCE[status].label)).toBeVisible()
  })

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

  it('calls a location «Activa» or «Inactiva» and a room type «Activo» or «Inactivo»', () => {
    render(
      <>
        <StatusBadge kind="location" status="active" />
        <StatusBadge kind="location" status="inactive" />
        <StatusBadge kind="room_type" status="active" />
        <StatusBadge kind="room_type" status="inactive" />
      </>,
    )

    expect(Object.values(LOCATION_STATUS_APPEARANCE).map(({ label }) => label)).toEqual([
      'Activa',
      'Inactiva',
    ])
    expect(Object.values(ROOM_TYPE_STATUS_APPEARANCE).map(({ label }) => label)).toEqual([
      'Activo',
      'Inactivo',
    ])
    for (const label of ['Activa', 'Inactiva', 'Activo', 'Inactivo']) {
      expect(screen.getByText(label)).toBeVisible()
    }
  })

  it('calls a season «Activa» or «Inactiva» and an extra charge «Activo» or «Inactivo»', () => {
    render(
      <>
        <StatusBadge kind="season" status="active" />
        <StatusBadge kind="season" status="inactive" />
        <StatusBadge kind="extra_charge" status="active" />
        <StatusBadge kind="extra_charge" status="inactive" />
      </>,
    )

    for (const label of ['Activa', 'Inactiva', 'Activo', 'Inactivo']) {
      expect(screen.getByText(label)).toBeVisible()
    }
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
