import { renderWithProviders as renderScreen } from '../../shared/testing/render-with-providers'
import type { LocationSummary } from '../locations/locations-api'
import type { RoomTypeSummary } from '../room-types/room-types-api'
import { roomTypeSummary } from '../room-types/room-types-test-helpers'
import type { RoomSummary } from './rooms-api'
import type { RequestHandler } from '../../shared/testing/api-test-helpers'

export { roomTypeSummary }

export function roomSummary(overrides: Partial<RoomSummary> = {}): RoomSummary {
  return {
    id: 1,
    code: '101',
    location: { id: 1, name: 'Centro' },
    room_type: { id: 1, name: 'Doble', category: 'room' },
    status: 'available',
    is_active: true,
    notes: null,
    ...overrides,
  }
}

export function locationSummary(overrides: Partial<LocationSummary> = {}): LocationSummary {
  return {
    id: 1,
    name: 'Centro',
    address: 'Calle 1',
    is_active: true,
    active_rooms_count: 0,
    ...overrides,
  }
}

export const CENTRO = locationSummary({ id: 1, name: 'Centro' })
export const TORRE = locationSummary({ id: 2, name: 'Torre Norte' })
export const CERRADA = locationSummary({ id: 3, name: 'Cerrada', is_active: false })
export const DOBLE: RoomTypeSummary = roomTypeSummary({ id: 1, name: 'Doble' })
export const DEPARTAMENTO: RoomTypeSummary = roomTypeSummary({
  id: 2,
  name: 'Loft',
  category: 'apartment',
})
export const ANTIGUO: RoomTypeSummary = roomTypeSummary({ id: 3, name: 'Antiguo', is_active: false })

export interface RoomsApiData {
  rooms: RoomSummary[]
  locations?: LocationSummary[]
  roomTypes?: RoomTypeSummary[]
  /** Answers every POST and PATCH. */
  onWrite?: RequestHandler
}

/** A hotel API: the three catalogs the rooms screen reads, and a handler for the writes. */
export function roomsApi({
  rooms,
  locations = [CENTRO, TORRE, CERRADA],
  roomTypes = [DOBLE, DEPARTAMENTO, ANTIGUO],
  onWrite,
}: RoomsApiData): RequestHandler {
  return (path, init) => {
    if (init?.method === 'POST' || init?.method === 'PATCH') {
      return onWrite ? onWrite(path, init) : roomSummary()
    }
    if (path.startsWith('/habitaciones')) return rooms
    if (path.startsWith('/locaciones')) return locations
    if (path.startsWith('/tipos-habitacion')) return roomTypes
    throw new Error(`Unexpected request: ${path}`)
  }
}

/** Renders the rooms screen at its route; the hub and the reservation detail are routes too. */
export function renderWithProviders(ui: React.ReactNode) {
  return renderScreen(ui, {
    path: '/config/habitaciones',
    otherRoutes: {
      '/configuracion': <h1>Hub de configuración</h1>,
      '/reservaciones/:id': <h1>Detalle de la reservación</h1>,
    },
  })
}
