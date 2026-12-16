import type { RequestHandler } from '../../shared/testing/api-test-helpers'
import { renderWithProviders as renderScreen } from '../../shared/testing/render-with-providers'
import { Destination } from './Destination'
import type {
  AvailabilityResponse,
  AvailableRoom,
  CalendarBooking,
  CalendarResponse,
  CalendarRoom,
} from './availability-api'

/** «Today» of the tests: the default range is the 14 nights from here. */
export const TODAY_ISO = '2026-03-10'
export const DEFAULT_CHECK_OUT = '2026-03-24'

export function availableRoom(overrides: Partial<AvailableRoom> = {}): AvailableRoom {
  return {
    id: 1,
    code: '101',
    location: { id: 1, name: 'Centro' },
    room_type: { id: 1, name: 'Doble', category: 'room' },
    included_capacity: 2,
    max_capacity: 4,
    nightly_rate: '800.00',
    estimated_total: '11200.00',
    ...overrides,
  }
}

export function calendarBooking(overrides: Partial<CalendarBooking> = {}): CalendarBooking {
  return {
    reservation_id: 7,
    folio: 'R-0007',
    status: 'confirmed',
    guest_name: 'Lucía Pérez',
    check_in: '2026-03-12',
    check_out: '2026-03-15',
    ...overrides,
  }
}

export function calendarRoom(overrides: Partial<CalendarRoom> = {}): CalendarRoom {
  return {
    id: 1,
    code: '101',
    room_type: { id: 1, name: 'Doble', category: 'room' },
    status: 'available',
    is_out_of_service: false,
    bookings: [],
    ...overrides,
  }
}

export interface AvailabilityApiData {
  free?: AvailableRoom[]
  calendar?: CalendarResponse['locations']
}

export const FILTER_LOCATIONS = [
  { id: 1, name: 'Centro' },
  { id: 2, name: 'Torre Norte' },
]
export const FILTER_ROOM_TYPES = [
  { id: 1, name: 'Doble', category: 'room' },
  { id: 2, name: 'Loft', category: 'apartment' },
]

/** A hotel API for the availability screen: the two queries and the two catalogs of its filters. */
export function availabilityApi({ free = [], calendar = [] }: AvailabilityApiData = {}): RequestHandler {
  return (path) => {
    if (path.startsWith('/disponibilidad')) {
      const query = new URLSearchParams(path.split('?')[1])
      const response: AvailabilityResponse = {
        check_in: query.get('check_in') ?? '',
        check_out: query.get('check_out') ?? '',
        nights: 14,
        guests: Number(query.get('guests')),
        rooms: free,
      }
      return response
    }
    if (path.startsWith('/calendario')) {
      const query = new URLSearchParams(path.split('?')[1])
      const response: CalendarResponse = {
        check_in: query.get('check_in') ?? '',
        check_out: query.get('check_out') ?? '',
        locations: calendar,
      }
      return response
    }
    if (path.startsWith('/locaciones')) return FILTER_LOCATIONS
    if (path.startsWith('/tipos-habitacion')) return FILTER_ROOM_TYPES
    throw new Error(`Unexpected request: ${path}`)
  }
}

export function renderWithProviders(ui: React.ReactNode) {
  return renderScreen(ui, {
    path: '/disponibilidad',
    otherRoutes: {
      '/reservaciones/nueva': <Destination title="Nueva reservación" />,
      '/reservaciones/:id': <Destination title="Detalle de la reservación" />,
    },
  })
}
