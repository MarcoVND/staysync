import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { RoomKindLabel } from './RoomKindLabel'
import {
  roomKindMark,
  roomTypeCategoryLabel,
  roomTypeNameWithKind,
} from './room-kind'

describe('room kind helpers', () => {
  it('names each category in Spanish', () => {
    expect(roomTypeCategoryLabel('room')).toBe('Habitación')
    expect(roomTypeCategoryLabel('apartment')).toBe('Departamento')
  })

  it('marks only the apartment', () => {
    expect(roomKindMark('apartment')).toBe('Departamento')
    expect(roomKindMark('room')).toBeUndefined()
  })

  it('writes the name with its mark where there is no room for a tag', () => {
    expect(roomTypeNameWithKind('Loft', 'apartment')).toBe('Loft · Departamento')
    expect(roomTypeNameWithKind('Doble', 'room')).toBe('Doble')
  })
})

describe('RoomKindLabel', () => {
  it('shows the name with the «Departamento» tag for an apartment', () => {
    render(<RoomKindLabel name="Loft" category="apartment" />)

    expect(screen.getByText('Loft')).toBeInTheDocument()
    expect(screen.getByText('Departamento')).toBeInTheDocument()
  })

  it('shows only the name for a regular room', () => {
    render(<RoomKindLabel name="Doble" category="room" />)

    expect(screen.getByText('Doble')).toBeInTheDocument()
    expect(screen.queryByText('Departamento')).not.toBeInTheDocument()
  })

  it('without a name renders just the tag, or nothing for a room', () => {
    const { container, rerender } = render(<RoomKindLabel category="apartment" />)
    expect(screen.getByText('Departamento')).toBeInTheDocument()

    rerender(<RoomKindLabel category="room" />)
    expect(container).toBeEmptyDOMElement()
  })
})
