import { render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { describe, expect, it } from 'vitest'

import { PATH_MODULES } from '../../app/route-access'
import { Component as SettingsPage } from './SettingsPage'
import { SETTINGS_SECTIONS } from './settings-sections'

function renderHub() {
  return render(
    <MemoryRouter>
      <SettingsPage />
    </MemoryRouter>,
  )
}

describe('SettingsPage (the Configuración hub)', () => {
  it('has one card for each section of the hotel setup, in order', () => {
    renderHub()

    expect(screen.getByRole('heading', { level: 1, name: 'Configuración' })).toBeInTheDocument()
    const titles = within(screen.getByRole('list'))
      .getAllByRole('listitem')
      .map((item) => item.querySelector('span span')?.textContent)
    expect(titles).toEqual([
      'Locaciones',
      'Tipos de habitación',
      'Habitaciones',
      'Temporadas',
      'Políticas',
      'Cargos extra',
      'Usuarios',
    ])
  })

  it('links the sections that exist and keeps Usuarios reachable', () => {
    renderHub()

    expect(screen.getByRole('link', { name: /Locaciones/ })).toHaveAttribute(
      'href',
      '/config/locaciones',
    )
    expect(screen.getByRole('link', { name: /Tipos de habitación/ })).toHaveAttribute(
      'href',
      '/config/tipos',
    )
    expect(screen.getByRole('link', { name: /Habitaciones/ })).toHaveAttribute(
      'href',
      '/config/habitaciones',
    )
    expect(screen.getByRole('link', { name: /Temporadas/ })).toHaveAttribute(
      'href',
      '/config/temporadas',
    )
    expect(screen.getByRole('link', { name: /Usuarios/ })).toHaveAttribute(
      'href',
      '/config/usuarios',
    )
  })

  it('shows the sections not built yet as disabled cards that say «Próximamente»', () => {
    renderHub()

    const pending = SETTINGS_SECTIONS.filter((section) => section.path === null)
    expect(pending.map((section) => section.title)).toEqual([
      'Políticas',
      'Cargos extra',
    ])
    for (const section of pending) {
      expect(screen.queryByRole('link', { name: new RegExp(section.title) })).not.toBeInTheDocument()
    }
    expect(screen.getAllByText('Próximamente')).toHaveLength(pending.length)
    expect(
      screen.getByText('Políticas').closest('[aria-disabled="true"]'),
    ).toBeInTheDocument()
  })

  it('only links to pages the manager can open', () => {
    for (const section of SETTINGS_SECTIONS) {
      if (section.path === null) continue
      expect(PATH_MODULES[section.path], section.path).toContain(
        section.id === 'users' ? 'users' : 'configuration',
      )
    }
  })
})
