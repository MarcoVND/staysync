import { hotelClient } from '../auth'

const SUBSCRIPTIONS_PATH = '/push/suscripciones'

/** The VAPID public key; null while the server has none (then there are no pushes to activate). */
export async function fetchPublicKey(): Promise<string | null> {
  const response = await hotelClient.request<{ public_key: string | null }>('/push/clave-publica')
  return response.public_key
}

export function saveSubscription(subscription: PushSubscription): Promise<undefined> {
  const { endpoint, keys } = subscription.toJSON()
  return hotelClient.request<undefined>(SUBSCRIPTIONS_PATH, {
    method: 'POST',
    body: { endpoint, keys: { p256dh: keys?.p256dh, auth: keys?.auth } },
  })
}

export function removeSubscription(endpoint: string): Promise<undefined> {
  return hotelClient.request<undefined>(SUBSCRIPTIONS_PATH, { method: 'DELETE', body: { endpoint } })
}
