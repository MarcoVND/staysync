/*
 * Service worker of StaySync: push notifications only (TEC-09). It caches nothing and does not touch the
 * requests, so a new version of the app is never hidden behind an old one.
 *
 * It is served as it is from `/sw.js` (the root, so that its scope is the whole app).
 */

const DEFAULT_TITLE = 'StaySync'
const HOME_PATH = '/'

self.addEventListener('install', () => {
  self.skipWaiting()
})

self.addEventListener('activate', (event) => {
  // Without this, the tabs already open could not be taken to another screen until they reload.
  event.waitUntil(self.clients.claim())
})

function readMessage(data) {
  try {
    return data?.json() ?? {}
  } catch {
    return {}
  }
}

self.addEventListener('push', (event) => {
  // `{ title, body, path, tag }`. Browsers require a notification for every push, even an unreadable one.
  const message = readMessage(event.data)
  event.waitUntil(
    self.registration.showNotification(message.title || DEFAULT_TITLE, {
      body: message.body || undefined,
      tag: message.tag || undefined,
      icon: '/icons/icon-192.png',
      badge: '/icons/badge-96.png',
      lang: 'es',
      data: { path: message.path },
    }),
  )
})

/** The URL to open: only screens of this app. */
function targetUrl(path) {
  const home = new URL(HOME_PATH, self.location.origin)
  if (typeof path !== 'string') return home.href
  try {
    const url = new URL(path, self.location.origin)
    return url.origin === self.location.origin ? url.href : home.href
  } catch {
    return home.href
  }
}

async function openScreen(url) {
  const tabs = await self.clients.matchAll({ type: 'window', includeUncontrolled: true })
  const tab = tabs.find((candidate) => candidate.url === url) ?? tabs[0]
  if (tab) {
    try {
      await tab.focus()
      if (tab.url !== url) await tab.navigate(url)
      return
    } catch {
      // The tab closed, or this worker does not control it: open another one.
    }
  }
  await self.clients.openWindow(url)
}

self.addEventListener('notificationclick', (event) => {
  event.notification.close()
  event.waitUntil(openScreen(targetUrl(event.notification.data?.path)))
})
