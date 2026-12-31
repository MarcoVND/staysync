import { vi } from 'vitest'

export const PUBLIC_KEY = 'BAEC' // the bytes 4, 1, 2
export const OLD_KEY = 'BAED'


function bytesOf(key: string): ArrayBuffer {
  return Uint8Array.from(atob(key), (character) => character.charCodeAt(0)).buffer
}

/** The Push API jsdom does not have. Every new subscription has another endpoint, like in a browser. */
export function mockPushBrowser({
  permission = 'default',
  answer = 'granted',
  subscribedWith,
}: {
  permission?: NotificationPermission
  /** What the person answers to the question of the browser. */
  answer?: NotificationPermission
  /** The key of the subscription the browser already has. */
  subscribedWith?: string
} = {}) {
  let count = 0
  let current: PushSubscription | null = null

  function create(applicationServerKey: ArrayBuffer): PushSubscription {
    count += 1
    const endpoint = `https://fcm.googleapis.com/${String(count)}`
    return {
      endpoint,
      options: { applicationServerKey, userVisibleOnly: true },
      toJSON: () => ({ endpoint, keys: { p256dh: 'llave', auth: 'secreto' } }),
      unsubscribe: vi.fn(() => {
        current = null
        return Promise.resolve(true)
      }),
    } as unknown as PushSubscription
  }

  if (subscribedWith) current = create(bytesOf(subscribedWith))
  const pushManager = {
    getSubscription: () => Promise.resolve(current),
    subscribe: vi.fn(({ applicationServerKey }: { applicationServerKey: Uint8Array<ArrayBuffer> }) => {
      current = create(applicationServerKey.buffer)
      return Promise.resolve(current)
    }),
  }
  const registration = { pushManager }
  const notification = {
    permission,
    requestPermission: vi.fn(() => {
      notification.permission = answer
      return Promise.resolve(answer)
    }),
  }
  vi.stubGlobal('PushManager', class {})
  vi.stubGlobal('Notification', notification)
  Object.defineProperty(navigator, 'serviceWorker', {
    configurable: true,
    value: {
      register: vi.fn(() => Promise.resolve(registration)),
      ready: Promise.resolve(registration),
      getRegistration: () => Promise.resolve(registration),
    },
  })
  return { notification, pushManager, subscription: () => current }
}

export function removePushBrowser() {
  Reflect.deleteProperty(navigator, 'serviceWorker')
}
