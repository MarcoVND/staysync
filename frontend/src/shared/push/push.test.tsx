import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { hotelSessionStore, logoutHotelUser, setLoginNavigator } from '../auth'
import { ToastProvider } from '../design-system'
import { apiFailure, mockApi, signInAs } from '../testing/api-test-helpers'
import { PushNotificationsCard } from './PushNotificationsCard'
import { PushSync } from './PushSync'
import { mockPushBrowser, OLD_KEY, PUBLIC_KEY, removePushBrowser } from './push-test-helpers'

const FIRST = 'https://fcm.googleapis.com/1'
const SECOND = 'https://fcm.googleapis.com/2'
const taken = () => apiFailure(409, 'push_subscription_taken', 'Este dispositivo es de otra cuenta')

/** The API of the pushes; `onSave` may fail. Returns the calls that change something. */
function mockPushApi({
  publicKey = PUBLIC_KEY as string | null,
  onSave = () => {},
  onRemove = () => {},
}: { publicKey?: string | null; onSave?: () => void; onRemove?: () => void } = {}) {
  const calls: string[] = []
  mockApi((path, init) => {
    if (path === '/push/clave-publica') return { public_key: publicKey }
    const endpoint = (init?.body as { endpoint?: string } | undefined)?.endpoint ?? ''
    calls.push(`${init?.method ?? 'GET'} ${path} ${endpoint}`.trim())
    if (init?.method === 'POST' && path === '/push/suscripciones') onSave()
    if (init?.method === 'DELETE') onRemove()
    return undefined
  })
  return calls
}

function renderCard() {
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <ToastProvider>
        <PushNotificationsCard />
      </ToastProvider>
    </QueryClientProvider>,
  )
}

beforeEach(() => {
  signInAs('housekeeping')
})
afterEach(() => {
  vi.restoreAllMocks()
  vi.useRealTimers()
  removePushBrowser()
  hotelSessionStore.clear()
})

describe('PushNotificationsCard', () => {
  it('asks for the permission only when it is touched, and saves the device', async () => {
    const { notification } = mockPushBrowser()
    const calls = mockPushApi()
    renderCard()
    const button = await screen.findByRole('button', { name: 'Activar notificaciones' })
    expect(notification.requestPermission).not.toHaveBeenCalled()

    await userEvent.click(button)

    expect(await screen.findByRole('button', { name: 'Desactivar' })).toBeInTheDocument()
    expect(calls).toEqual([`POST /push/suscripciones ${FIRST}`])
  })

  it('explains how to allow them when the person blocks them', async () => {
    const { subscription } = mockPushBrowser({ answer: 'denied' })
    const calls = mockPushApi()
    renderCard()

    await userEvent.click(await screen.findByRole('button', { name: 'Activar notificaciones' }))

    expect(await screen.findByText(/Bloqueaste las notificaciones/)).toBeInTheDocument()
    expect(subscription()).toBeNull()
    expect(calls).toEqual([])
  })

  it('does not look active when the server could not save the device', async () => {
    const { subscription } = mockPushBrowser()
    mockPushApi({
      onSave: () => {
        throw apiFailure(500, 'internal_error', 'Error')
      },
    })
    renderCard()

    await userEvent.click(await screen.findByRole('button', { name: 'Activar notificaciones' }))

    expect(await screen.findByText('No se pudieron activar las notificaciones')).toBeInTheDocument()
    expect(subscription()).toBeNull()
    expect(await screen.findByRole('button', { name: 'Activar notificaciones' })).toBeEnabled()
  })

  it('says what to turn on when the browser has its push service off, like Brave', async () => {
    const { pushManager } = mockPushBrowser()
    pushManager.subscribe.mockRejectedValue(new DOMException('push service error', 'AbortError'))
    const calls = mockPushApi()
    renderCard()

    await userEvent.click(await screen.findByRole('button', { name: 'Activar notificaciones' }))

    expect(await screen.findByText(/Si usas Brave, activa/)).toBeInTheDocument()
    expect(calls).toEqual([])
  })

  it('makes another subscription when the device was left with another hotel', async () => {
    let first = true
    mockPushBrowser()
    const calls = mockPushApi({
      onSave: () => {
        if (first) {
          first = false
          throw taken()
        }
      },
    })
    renderCard()

    await userEvent.click(await screen.findByRole('button', { name: 'Activar notificaciones' }))

    expect(await screen.findByRole('button', { name: 'Desactivar' })).toBeInTheDocument()
    expect(calls).toEqual([
      `POST /push/suscripciones ${FIRST}`,
      `POST /push/suscripciones ${SECOND}`,
    ])
  })

  it('deactivates the browser and the server', async () => {
    const { subscription } = mockPushBrowser({ permission: 'granted', subscribedWith: PUBLIC_KEY })
    const calls = mockPushApi()
    renderCard()

    await userEvent.click(await screen.findByRole('button', { name: 'Desactivar' }))

    expect(await screen.findByRole('button', { name: 'Activar notificaciones' })).toBeInTheDocument()
    expect(subscription()).toBeNull()
    expect(calls).toEqual([`DELETE /push/suscripciones ${FIRST}`])
  })

  it('offers nothing to press while the server has no keys', async () => {
    mockPushBrowser()
    mockPushApi({ publicKey: null })
    renderCard()

    expect(await screen.findByText(/todavía no están disponibles/)).toBeInTheDocument()
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
  })

  it('says when the browser cannot get them, and what to do on an iPhone', () => {
    renderCard()
    expect(screen.getByText('Este navegador no permite recibir notificaciones.')).toBeInTheDocument()

    vi.spyOn(navigator, 'userAgent', 'get').mockReturnValue('Mozilla/5.0 (iPhone; CPU iPhone OS 18_0)')
    renderCard()
    expect(screen.getByText(/agrega StaySync a la pantalla de inicio/)).toBeInTheDocument()
    const steps = screen.getAllByRole('listitem').map((step) => step.textContent)
    expect(steps).toHaveLength(5)
    expect(steps[0]).toContain('Safari')
    expect(steps[2]).toContain('Agregar a inicio')
  })
})

describe('PushSync', () => {
  it('saves an active browser again for whoever is signed in, without asking', async () => {
    const { notification } = mockPushBrowser({ permission: 'granted', subscribedWith: PUBLIC_KEY })
    const calls = mockPushApi()
    render(<PushSync />)

    await waitFor(() => {
      expect(calls).toEqual([`POST /push/suscripciones ${FIRST}`])
    })
    expect(notification.requestPermission).not.toHaveBeenCalled()
  })

  it('replaces a subscription made with an old key', async () => {
    mockPushBrowser({ permission: 'granted', subscribedWith: OLD_KEY })
    const calls = mockPushApi()
    render(<PushSync />)

    await waitFor(() => {
      expect(calls).toEqual([`POST /push/suscripciones ${SECOND}`])
    })
  })

  it('does not activate a browser that was not', async () => {
    const { pushManager } = mockPushBrowser({ permission: 'granted' })
    const calls = mockPushApi()
    render(<PushSync />)
    await new Promise((resolve) => setTimeout(resolve, 0))

    expect(pushManager.subscribe).not.toHaveBeenCalled()
    expect(calls).toEqual([])
  })
})

describe('logout', () => {
  async function activeBrowser(options: Parameters<typeof mockPushApi>[0] = {}) {
    const browser = mockPushBrowser({ permission: 'granted', subscribedWith: PUBLIC_KEY })
    const calls = mockPushApi(options)
    const navigate = vi.fn()
    setLoginNavigator(navigate)
    render(<PushSync />)
    await waitFor(() => {
      expect(calls).toHaveLength(1)
    })
    calls.length = 0
    return { browser, calls, navigate }
  }

  it('removes the device while the session is still open', async () => {
    const { browser, calls, navigate } = await activeBrowser()

    await logoutHotelUser()

    expect(calls).toEqual([`DELETE /push/suscripciones ${FIRST}`, 'POST /auth/logout'])
    expect(browser.subscription()).toBeNull()
    expect(navigate).toHaveBeenCalledWith('/login')
  })

  it('leaves the browser without pushes even if the API fails', async () => {
    const { browser, navigate } = await activeBrowser({
      onRemove: () => {
        throw apiFailure(500, 'internal_error', 'Error')
      },
    })

    await logoutHotelUser()

    expect(browser.subscription()).toBeNull()
    expect(hotelSessionStore.getSession()).toBeNull()
    expect(navigate).toHaveBeenCalledWith('/login')
  })

  it('does not wait forever for a browser that does not answer', async () => {
    const { browser, navigate } = await activeBrowser()
    vi.spyOn(browser.pushManager, 'getSubscription').mockReturnValue(new Promise(() => {}))
    vi.useFakeTimers()

    const leaving = logoutHotelUser()
    await vi.advanceTimersByTimeAsync(3000)
    await leaving

    expect(navigate).toHaveBeenCalledWith('/login')
  })
})
