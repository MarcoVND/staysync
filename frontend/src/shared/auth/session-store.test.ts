import { describe, expect, it, vi } from 'vitest'

import { hotelSessionStore, type HotelUser } from './hotel-session'
import { panelSessionStore, type PanelUser } from './panel-session'
import { createSessionStore } from './session-store'

const hotelUser: HotelUser = {
  id: 1,
  full_name: 'Ana López',
  email: 'ana@hotel.mx',
  role: 'manager',
  location_id: null, location: null,
  hotel_name: 'Hotel Real del Gorrión',
  hotel_timezone: 'America/Mexico_City',
  home_module: 'dashboard',
  modules: ['dashboard'],
}
const panelUser: PanelUser = {
  id: 9,
  full_name: 'Root',
  email: 'root@staysync.dev',
  role: 'super_admin',
  mfa_enabled: true,
  modules: ['hotel_list'],
}

describe('createSessionStore', () => {
  it('starts without a session and keeps the one it is given', () => {
    const store = createSessionStore<string>()
    expect(store.getSession()).toBeNull()

    store.setSession({ accessToken: 'token', user: 'ana' })

    expect(store.getSession()).toEqual({ accessToken: 'token', user: 'ana' })
  })

  it('notifies subscribers on every change until they unsubscribe', () => {
    const store = createSessionStore<string>()
    const listener = vi.fn()
    const unsubscribe = store.subscribe(listener)

    store.setSession({ accessToken: 'token', user: 'ana' })
    store.clear()
    unsubscribe()
    store.setSession({ accessToken: 'other', user: 'beto' })

    expect(listener).toHaveBeenCalledTimes(2)
  })

  it('never writes the session to the browser storage', () => {
    const setItem = vi.spyOn(Storage.prototype, 'setItem')
    const store = createSessionStore<string>()

    store.setSession({ accessToken: 'secret-token', user: 'ana' })

    expect(setItem).not.toHaveBeenCalled()
    expect(JSON.stringify({ ...localStorage, ...sessionStorage })).not.toContain('secret-token')
    setItem.mockRestore()
  })
})

describe('hotel and panel sessions', () => {
  it('are independent stores: one never sees or clears the other', () => {
    hotelSessionStore.setSession({
      accessToken: 'hotel-token',
      user: hotelUser,
    })
    panelSessionStore.setSession({
      accessToken: 'panel-token',
      user: panelUser,
    })

    expect(hotelSessionStore.getSession()?.accessToken).toBe('hotel-token')
    expect(panelSessionStore.getSession()?.accessToken).toBe('panel-token')

    hotelSessionStore.clear()

    expect(hotelSessionStore.getSession()).toBeNull()
    expect(panelSessionStore.getSession()?.accessToken).toBe('panel-token')

    panelSessionStore.clear()
    expect(panelSessionStore.getSession()).toBeNull()
  })

  it('do not notify each other', () => {
    const hotelListener = vi.fn()
    const unsubscribe = hotelSessionStore.subscribe(hotelListener)

    panelSessionStore.setSession({
      accessToken: 'panel-token',
      user: panelUser,
    })
    panelSessionStore.clear()
    unsubscribe()

    expect(hotelListener).not.toHaveBeenCalled()
  })
})
