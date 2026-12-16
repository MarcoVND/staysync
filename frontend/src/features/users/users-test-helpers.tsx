import {
  renderWithProviders as renderScreen,
  type RenderOptions,
} from '../../shared/testing/render-with-providers'
import type { UserDetail, UserPage, UserSummary } from './users-api'

export function userSummary(overrides: Partial<UserSummary> = {}): UserSummary {
  return {
    id: 1,
    full_name: 'Ana López',
    email: 'ana@hotel.mx',
    role: 'manager',
    location: null,
    is_active: true,
    last_login_at: null,
    pending_activation: false,
    ...overrides,
  }
}

export function userDetail(overrides: Partial<UserDetail> = {}): UserDetail {
  return {
    ...userSummary(),
    last_modified_by: null,
    last_modified_at: null,
    ...overrides,
  }
}

export function userPage(items: UserSummary[], overrides: Partial<UserPage> = {}): UserPage {
  return { items, total: items.length, page: 1, page_size: 10, ...overrides }
}

/** Renders a users screen (the list by default); the list is also a route, for the «Volver» links. */
export function renderWithProviders(
  ui: React.ReactNode,
  options: Partial<Pick<RenderOptions, 'path' | 'routePath'>> = {},
) {
  return renderScreen(ui, {
    path: options.path ?? '/config/usuarios',
    routePath: options.routePath ?? '/config/usuarios',
    otherRoutes: { '/config/usuarios': <p>Lista de usuarios</p> },
  })
}
