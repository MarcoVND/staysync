import type { PlatformHotel, PlatformHotelDetail } from './hotels-api'

export const HOTELS = '/plataforma/hoteles'

export function hotel(overrides: Partial<PlatformHotel> = {}): PlatformHotel {
  return {
    id: 7,
    name: 'Hotel Real del Gorrión',
    slug: 'real-del-gorrion',
    status: 'active',
    contact_email: 'contacto@gorrion.mx',
    contact_phone: '55 1234 5678',
    created_at: '2026-03-01T18:00:00Z',
    ...overrides,
  }
}

export function hotelDetail(overrides: Partial<PlatformHotelDetail> = {}): PlatformHotelDetail {
  return {
    ...hotel(),
    managers: [
      {
        id: 1,
        full_name: 'Ana López',
        email: 'ana@gorrion.mx',
        is_active: true,
        last_login_at: '2026-12-01T16:00:00Z',
        has_password: true,
      },
      {
        id: 2,
        full_name: 'Beto Ruiz',
        email: 'beto@gorrion.mx',
        is_active: true,
        last_login_at: null,
        has_password: false,
      },
    ],
    history: [
      {
        id: 30,
        action: 'hotel_updated',
        entity_type: 'hotel',
        entity_id: 7,
        actor_name: 'Rosa Prueba',
        old_values: { contact_phone: null },
        new_values: { contact_phone: '55 1234 5678' },
        created_at: '2026-12-02T16:00:00Z',
      },
    ],
    ...overrides,
  }
}

export function page(items: PlatformHotel[], total = items.length) {
  return { items, total, page: 1, page_size: 20 }
}
