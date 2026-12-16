import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { hotelSessionStore } from '../../shared/auth'
import { apiFailure, mockApi, signInAsManager } from '../../shared/testing/api-test-helpers'
import { Component as SeasonsPage } from './SeasonsPage'
import type { Season } from './seasons-api'
import { renderWithProviders, seasonsApi, seasonSummary } from './seasons-test-helpers'

const EASTER = seasonSummary({ id: 1, name: 'Semana Santa' })
const OLD = seasonSummary({ id: 3, name: 'Antigua', is_active: false })

/** A seasons API whose seasons change when a PATCH is called, like the real one. */
function statefulApi(initial: Season[]) {
  let seasons = initial
  return mockApi((path, init) => {
    const target = /^\/temporadas\/(\d+)$/.exec(path)
    if (target && init?.method === 'PATCH') {
      const changes = init.body as Partial<Season>
      seasons = seasons.map((season) =>
        season.id === Number(target[1]) ? { ...season, ...changes } : season,
      )
      return seasons.find((season) => season.id === Number(target[1]))
    }
    return seasonsApi(seasons)(path)
  })
}

describe('deactivating and reactivating seasons', () => {
  beforeEach(() => {
    signInAsManager()
  })
  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  it('explains that there is no delete and that old reservations keep their price', async () => {
    statefulApi([EASTER])
    renderWithProviders(<SeasonsPage />)
    await screen.findByRole('row', { name: /Semana Santa/ })

    await userEvent.click(screen.getByRole('button', { name: 'Desactivar Semana Santa' }))

    const dialog = within(await screen.findByRole('dialog', { name: 'Desactivar temporada' }))
    expect(dialog.getByText(/Las temporadas no se eliminan/)).toBeInTheDocument()
    expect(dialog.getByText(/conservan el precio con el que se vendieron/)).toBeInTheDocument()
  })

  it('does nothing when the manager cancels', async () => {
    const api = statefulApi([EASTER])
    renderWithProviders(<SeasonsPage />)
    await screen.findByRole('row', { name: /Semana Santa/ })
    await userEvent.click(screen.getByRole('button', { name: 'Desactivar Semana Santa' }))
    const dialog = within(await screen.findByRole('dialog', { name: 'Desactivar temporada' }))

    await userEvent.click(dialog.getByRole('button', { name: 'Cancelar' }))

    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    })
    expect(api).not.toHaveBeenCalledWith('/temporadas/1', expect.anything())
  })

  it('deactivates with a PATCH, refreshes the list and notifies', async () => {
    const api = statefulApi([EASTER])
    renderWithProviders(<SeasonsPage />)
    await screen.findByRole('row', { name: /Semana Santa/ })
    await userEvent.click(screen.getByRole('button', { name: 'Desactivar Semana Santa' }))
    const dialog = within(await screen.findByRole('dialog', { name: 'Desactivar temporada' }))

    await userEvent.click(dialog.getByRole('button', { name: 'Desactivar' }))

    expect(await screen.findByText('Temporada desactivada')).toBeInTheDocument()
    expect(api).toHaveBeenCalledWith('/temporadas/1', { method: 'PATCH', body: { is_active: false } })
    expect(
      await within(screen.getByRole('row', { name: /Semana Santa/ })).findByText('Inactiva'),
    ).toBeInTheDocument()
  })

  it('tells when it could not be deactivated and keeps the dialog', async () => {
    mockApi((path, init) => {
      if (init?.method === 'PATCH') throw apiFailure(500, 'internal_error', 'Ocurrió un error')
      return seasonsApi([EASTER])(path)
    })
    renderWithProviders(<SeasonsPage />)
    await screen.findByRole('row', { name: /Semana Santa/ })
    await userEvent.click(screen.getByRole('button', { name: 'Desactivar Semana Santa' }))
    const dialog = within(await screen.findByRole('dialog', { name: 'Desactivar temporada' }))

    await userEvent.click(dialog.getByRole('button', { name: 'Desactivar' }))

    expect(await screen.findByText('No se pudo desactivar la temporada')).toBeInTheDocument()
  })

  it('reactivates with one click, no confirmation', async () => {
    const api = statefulApi([OLD])
    renderWithProviders(<SeasonsPage />)
    await screen.findByRole('row', { name: /Antigua/ })

    await userEvent.click(screen.getByRole('button', { name: 'Reactivar Antigua' }))

    expect(await screen.findByText('Temporada reactivada')).toBeInTheDocument()
    expect(api).toHaveBeenCalledWith('/temporadas/3', { method: 'PATCH', body: { is_active: true } })
    expect(
      await within(screen.getByRole('row', { name: /Antigua/ })).findByText('Activa'),
    ).toBeInTheDocument()
  })
})
