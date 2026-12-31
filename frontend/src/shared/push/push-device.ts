import { ApiError } from '../api'
import { fetchPublicKey, removeSubscription, saveSubscription } from './push-api'

const SERVICE_WORKER_URL = '/sw.js'
const SUBSCRIPTION_TAKEN = 'push_subscription_taken'

/** `install-required`: an iPhone or iPad, where only an app added to the home screen gets pushes. */
export type PushSupport = 'supported' | 'install-required' | 'unsupported'

function isAppleMobile(): boolean {
  // iPadOS says it is a Mac; no Mac has a touch screen.
  return (
    /iPhone|iPad|iPod/.test(navigator.userAgent) ||
    (navigator.userAgent.includes('Macintosh') && navigator.maxTouchPoints > 1)
  )
}

export function pushSupport(): PushSupport {
  // The three need HTTPS (or localhost): over plain http they are missing.
  if ('serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window) {
    return 'supported'
  }
  const installed = window.matchMedia('(display-mode: standalone)').matches
  return isAppleMobile() && !installed ? 'install-required' : 'unsupported'
}

function decodeKey(key: string): Uint8Array<ArrayBuffer> {
  const binary = atob(key.replace(/-/g, '+').replace(/_/g, '/'))
  return Uint8Array.from(binary, (character) => character.charCodeAt(0))
}

function usesKey(subscription: PushSubscription, key: Uint8Array): boolean {
  const current = subscription.options.applicationServerKey
  if (current === null) return false
  const bytes = new Uint8Array(current)
  return bytes.length === key.length && bytes.every((byte, index) => byte === key[index])
}

async function currentSubscription(): Promise<PushSubscription | null> {
  if (pushSupport() !== 'supported') return null
  const registration = await navigator.serviceWorker.getRegistration()
  return (await registration?.pushManager.getSubscription()) ?? null
}

/** The subscription of this browser for the key of the server; one made with an old key is replaced. */
async function subscribe(publicKey: string): Promise<PushSubscription> {
  await navigator.serviceWorker.register(SERVICE_WORKER_URL)
  const { pushManager } = await navigator.serviceWorker.ready
  const applicationServerKey = decodeKey(publicKey)
  const existing = await pushManager.getSubscription()
  if (existing) {
    if (usesKey(existing, applicationServerKey)) return existing
    await existing.unsubscribe()
  }
  return pushManager.subscribe({ userVisibleOnly: true, applicationServerKey })
}

/** Subscribes and saves it for the signed-in user. */
async function subscribeAndSave(publicKey: string): Promise<void> {
  const subscription = await subscribe(publicKey)
  try {
    await saveSubscription(subscription)
  } catch (error) {
    if (!(error instanceof ApiError) || error.code !== SUBSCRIPTION_TAKEN) throw error
    // The device was left with an account of another hotel: a new subscription has another address.
    await subscription.unsubscribe()
    await saveSubscription(await subscribe(publicKey))
  }
}

export interface PushDeviceState {
  /** Null: the server has no keys, so there is nothing to activate. */
  publicKey: string | null
  permission: NotificationPermission
  active: boolean
}

export async function readPushDevice(): Promise<PushDeviceState> {
  const [publicKey, subscription] = await Promise.all([fetchPublicKey(), currentSubscription()])
  const { permission } = Notification
  return { publicKey, permission, active: permission === 'granted' && subscription !== null }
}

/**
 * Asks for the permission and subscribes this browser. Call it from a click, before any `await`: browsers
 * only show the question as the answer to a gesture. Returns what the person answered.
 */
export async function activatePush(publicKey: string): Promise<NotificationPermission> {
  const permission = await Notification.requestPermission()
  if (permission !== 'granted') return permission
  try {
    await subscribeAndSave(publicKey)
  } catch (error) {
    // Never a browser that looks active but that the server does not know.
    await (await currentSubscription())?.unsubscribe()
    throw error
  }
  return permission
}

/** Stops the pushes of this browser, on both sides: if one fails, the other is enough. */
export async function deactivatePush(): Promise<void> {
  const subscription = await currentSubscription()
  if (subscription === null) return
  const [removed, unsubscribed] = await Promise.allSettled([
    removeSubscription(subscription.endpoint),
    subscription.unsubscribe(),
  ])
  if (unsubscribed.status === 'rejected' && removed.status === 'rejected') throw removed.reason
}

/**
 * When the app opens: a browser that was already active is saved again for whoever is signed in now (the
 * session may have expired without a logout) and with the current key. It asks nothing and activates nothing.
 */
export async function syncPush(): Promise<void> {
  if ((await currentSubscription()) === null || Notification.permission !== 'granted') return
  const publicKey = await fetchPublicKey()
  if (publicKey !== null) await subscribeAndSave(publicKey)
}
