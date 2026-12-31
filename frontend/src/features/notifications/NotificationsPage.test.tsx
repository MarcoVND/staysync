import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { hotelSessionStore } from '../../shared/auth'
import { apiFailure, mockApi, signInAs } from '../../shared/testing/api-test-helpers'
import { renderWithProviders } from '../../shared/testing/render-with-providers'
import { UrlProbe } from '../../shared/testing/UrlProbe'
import type { NotificationPage } from './notifications-api'
import { notificationPage, userNotification } from './notifications-test-helpers'
import { Component as NotificationsPage } from './NotificationsPage'

function renderPage(path = '/notificaciones') {
  renderWithProviders(
    <>
      <NotificationsPage />
      <UrlProbe />
    </>,
    {
      path,
      routePath: '/notificaciones',
      otherRoutes: { '/mantenimiento/4': <h1>Reporte 4</h1> },
    },
  )
}

/** The API with one inbox. `readFails` breaks the marks. */
function mockInbox(inbox: NotificationPage, { readFails = false } = {}) {
  let current = inbox
  return mockApi((path, init) => {
    if (init?.method === 'POST') {
      if (readFails) throw apiFailure(500, 'internal_error', 'Error')
      const all = path === '/notificaciones/leidas'
      const items = current.items.map((item) =>
        all || path === `/notificaciones/${String(item.id)}/leida`
          ? { ...item, read_at: '2026-03-01T16:00:00Z' }
          : item,
      )
      current = { ...current, items, unread_count: all ? 0 : current.unread_count - 1 }
      return undefined
    }
    return current
  })
}

const MARK_ALL = 'Marcar todas como leídas'

describe('NotificationsPage', () => {
  beforeEach(() => {
    signInAs('housekeeping')
  })
  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  it('shows the title, the text, the time of the hotel and whether it was read, in words', async () => {
    const read = userNotification({
      id: 6,
      type: 'room_dirty',
      title: 'Habitación por limpiar',
      body: null,
      path: '/pendientes',
      read_at: '2026-03-01T15:30:00Z',
    })
    const request = mockInbox(notificationPage({ items: [userNotification(), read], unread_count: 1 }))
    renderPage()

    const list = await screen.findByRole('list', { name: 'Avisos' })
    const [first, second] = within(list).getAllByRole('link')
    expect(first).toHaveTextContent('Falla reportada')
    expect(first).toHaveTextContent('Habitación 101: la regadera gotea')
    expect(first).toHaveTextContent('09:00')
    expect(first).toHaveTextContent('Sin leer')
    expect(second).toHaveTextContent('Leída')
    expect(second).toHaveAttribute('href', '/pendientes')
    expect(request.mock.calls.map(([path]) => path)).toContain('/notificaciones?page=1&page_size=10')
    expect(screen.getByText('Notificaciones en este dispositivo')).toBeInTheDocument()
  })

  it('marks a notice as read and goes to its screen', async () => {
    const request = mockInbox(notificationPage())
    renderPage()

    await userEvent.click(await screen.findByRole('link', { name: /Falla reportada/ }))

    expect(await screen.findByRole('heading', { name: 'Reporte 4' })).toBeInTheDocument()
    expect(request).toHaveBeenCalledWith('/notificaciones/7/leida', { method: 'POST' })
  })

  it('goes to the screen even if the mark fails', async () => {
    mockInbox(notificationPage(), { readFails: true })
    renderPage()

    await userEvent.click(await screen.findByRole('link', { name: /Falla reportada/ }))

    expect(await screen.findByRole('heading', { name: 'Reporte 4' })).toBeInTheDocument()
  })

  it('does not mark again one that was already read', async () => {
    const read = userNotification({ read_at: '2026-03-01T15:30:00Z' })
    const request = mockInbox(notificationPage({ items: [read], unread_count: 0 }))
    renderPage()

    await userEvent.click(await screen.findByRole('link', { name: /Falla reportada/ }))

    expect(await screen.findByRole('heading', { name: 'Reporte 4' })).toBeInTheDocument()
    expect(request.mock.calls.filter(([, init]) => init?.method === 'POST')).toEqual([])
  })

  it('marks all as read, and then there is nothing left to mark', async () => {
    const request = mockInbox(notificationPage())
    renderPage()

    await userEvent.click(await screen.findByRole('button', { name: MARK_ALL }))

    await waitFor(() => {
      expect(screen.queryByRole('button', { name: MARK_ALL })).not.toBeInTheDocument()
    })
    expect(request).toHaveBeenCalledWith('/notificaciones/leidas', { method: 'POST' })
    expect(screen.getByRole('link', { name: /Falla reportada/ })).toHaveTextContent('Leída')
  })

  it('says when they could not be marked', async () => {
    mockInbox(notificationPage(), { readFails: true })
    renderPage()

    await userEvent.click(await screen.findByRole('button', { name: MARK_ALL }))

    expect(await screen.findByText('No se pudieron marcar como leídas')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: MARK_ALL })).toBeInTheDocument()
  })

  it('keeps the page in the URL and ignores an invalid one', async () => {
    const request = mockInbox(notificationPage({ total: 25 }))
    renderPage('/notificaciones?pagina=x&por-pagina=7')
    await screen.findByRole('list', { name: 'Avisos' })

    await userEvent.click(screen.getByRole('button', { name: /siguiente/i }))

    expect(screen.getByTestId('url')).toHaveTextContent('/notificaciones?pagina=2')
    await waitFor(() => {
      expect(request.mock.calls.map(([path]) => path)).toContain(
        '/notificaciones?page=2&page_size=10',
      )
    })
  })

  it('says when there are none', async () => {
    mockInbox(notificationPage({ items: [], unread_count: 0 }))
    renderPage()

    expect(await screen.findByText('Sin notificaciones')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: MARK_ALL })).not.toBeInTheDocument()
  })

  it('says when it could not load and tries again', async () => {
    let fails = true
    mockApi(() => {
      if (fails) throw apiFailure(500, 'internal_error', 'Error')
      return notificationPage()
    })
    renderPage()
    expect(await screen.findByText(/No pudimos cargar tus notificaciones/)).toBeInTheDocument()

    fails = false
    await userEvent.click(screen.getByRole('button', { name: 'Reintentar' }))

    expect(await screen.findByRole('link', { name: /Falla reportada/ })).toBeInTheDocument()
  })
})
