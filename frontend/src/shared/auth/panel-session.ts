import { createSessionStore } from './session-store'

/** The user of the StaySync admin panel (HU-34 defines the endpoints that return it). */
export interface PanelUser {
  id: number
  full_name: string
  email: string
  role: 'super_admin' | 'support'
}

/**
 * The session of the admin panel (`/admin`). It is a different store from the hotel app's, with
 * its own cookie and endpoints (`/api/plataforma/auth`), so the two sessions never mix.
 * Nothing uses it yet.
 */
export const panelSessionStore = createSessionStore<PanelUser>()
