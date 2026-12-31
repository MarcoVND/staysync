import { describe, expect, it } from 'vitest'

import { platformPathAfterLogin } from './platform-access'

const HOME = '/admin/hoteles'

describe('platformPathAfterLogin', () => {
  it('returns to the page that was asked for, also one with a parameter', () => {
    expect(platformPathAfterLogin('support', '/admin/hoteles/3', HOME)).toBe('/admin/hoteles/3')
    expect(platformPathAfterLogin('super_admin', '/admin/hoteles/nuevo', HOME)).toBe('/admin/hoteles/nuevo')
    expect(platformPathAfterLogin('support', '/admin/cuenta/seguridad', HOME)).toBe('/admin/cuenta/seguridad')
  })

  it('goes home when the role cannot open the page or it does not exist', () => {
    expect(platformPathAfterLogin('support', '/admin/hoteles/nuevo', HOME)).toBe(HOME)
    expect(platformPathAfterLogin('support', '/admin/equipo', HOME)).toBe(HOME)
    expect(platformPathAfterLogin('super_admin', '/admin/hoteles/3/otra', HOME)).toBe(HOME)
    expect(platformPathAfterLogin('super_admin', 'https://otro.sitio/admin/hoteles', HOME)).toBe(HOME)
    expect(platformPathAfterLogin('super_admin', null, HOME)).toBe(HOME)
  })
})
