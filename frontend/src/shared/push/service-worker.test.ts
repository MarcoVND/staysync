import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const SOURCE = readFileSync(resolve('public/sw.js'), 'utf8')
const ORIGIN = 'https://app.staysync.test'

interface Tab {
  url: string
  focus: () => Promise<void>
  navigate: (url: string) => Promise<void>
}

/** Runs the real `public/sw.js` against a fake worker scope. */
function startWorker(tabs: Tab[] = []) {
  const listeners = new Map<string, (event: unknown) => void>()
  const showNotification = vi.fn(() => Promise.resolve())
  const openWindow = vi.fn(() => Promise.resolve())
  const scope = {
    location: { origin: ORIGIN },
    registration: { showNotification },
    clients: { matchAll: () => Promise.resolve(tabs), openWindow, claim: () => Promise.resolve() },
    skipWaiting: vi.fn(),
    addEventListener: (type: string, listener: (event: unknown) => void) => {
      listeners.set(type, listener)
    },
  }
  new Function('self', SOURCE)(scope)

  async function dispatch(type: string, event: object) {
    let work: Promise<unknown> = Promise.resolve()
    listeners.get(type)?.({
      ...event,
      waitUntil: (promise: Promise<unknown>) => {
        work = promise
      },
    })
    await work
  }
  return { dispatch, showNotification, openWindow }
}

function tabAt(path: string, navigates = true): Tab {
  return {
    url: `${ORIGIN}${path}`,
    focus: vi.fn(() => Promise.resolve()),
    navigate: vi.fn(() => (navigates ? Promise.resolve() : Promise.reject(new TypeError()))),
  }
}

const click = (path: unknown) => ({ notification: { close: vi.fn(), data: { path } } })

describe('service worker', () => {
  let worker: ReturnType<typeof startWorker>
  beforeEach(() => {
    worker = startWorker()
  })

  it('shows the message of the push', async () => {
    const message = { title: 'Tarea asignada', body: 'Limpiar la 101', path: '/mis-tareas/9', tag: 't-5' }
    await worker.dispatch('push', { data: { json: () => message } })

    expect(worker.showNotification).toHaveBeenCalledWith(
      'Tarea asignada',
      expect.objectContaining({ body: 'Limpiar la 101', tag: 't-5', data: { path: '/mis-tareas/9' } }),
    )
  })

  it.each([
    null,
    {
      json: () => {
        throw new SyntaxError()
      },
    },
  ])('always shows something, even for a push it cannot read', async (data) => {
    await worker.dispatch('push', { data })
    expect(worker.showNotification).toHaveBeenCalledWith('StaySync', expect.anything())
  })

  it('opens the screen when the app is closed', async () => {
    await worker.dispatch('notificationclick', click('/mis-tareas/9'))
    expect(worker.openWindow).toHaveBeenCalledWith(`${ORIGIN}/mis-tareas/9`)
  })

  it('uses the tab that is already open', async () => {
    const tab = tabAt('/caja')
    worker = startWorker([tab])
    await worker.dispatch('notificationclick', click('/mis-tareas/9'))

    expect(tab.focus).toHaveBeenCalled()
    expect(tab.navigate).toHaveBeenCalledWith(`${ORIGIN}/mis-tareas/9`)
    expect(worker.openWindow).not.toHaveBeenCalled()
  })

  it('prefers the tab that already shows the screen and does not reload it', async () => {
    const [other, same] = [tabAt('/caja'), tabAt('/pendientes')]
    worker = startWorker([other, same])
    await worker.dispatch('notificationclick', click('/pendientes'))

    expect(same.focus).toHaveBeenCalled()
    expect(same.navigate).not.toHaveBeenCalled()
    expect(other.focus).not.toHaveBeenCalled()
  })

  it('opens another tab when the open one cannot be moved', async () => {
    worker = startWorker([tabAt('/caja', false)])
    await worker.dispatch('notificationclick', click('/pendientes'))
    expect(worker.openWindow).toHaveBeenCalledWith(`${ORIGIN}/pendientes`)
  })

  it.each(['https://evil.mx/x', '//evil.mx/x', 'javascript:alert(1)', undefined])(
    'never leaves the app (%s)',
    async (path) => {
      await worker.dispatch('notificationclick', click(path))
      expect(worker.openWindow).toHaveBeenCalledWith(`${ORIGIN}/`)
    },
  )
})
