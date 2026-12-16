import { render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { describe, expect, it } from 'vitest'

import { PATH_MODULES } from '../../app/route-access'
import { Component as SettingsPage, SettingsGrid } from './SettingsPage'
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
    expect(screen.getByRole('link', { name: /Políticas/ })).toHaveAttribute(
      'href',
      '/config/politicas',
    )
    expect(screen.getByRole('link', { name: /Cargos extra/ })).toHaveAttribute(
      'href',
      '/config/cargos-extra',
    )
    expect(screen.getByRole('link', { name: /Usuarios/ })).toHaveAttribute(
      'href',
      '/config/usuarios',
    )
  })

  it('has every section of the hotel setup built: none is left as «Próximamente»', () => {
    expect(SETTINGS_SECTIONS.filter((section) => section.path === null)).toEqual([])
    renderHub()

    expect(screen.queryByText('Próximamente')).not.toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Políticas/ })).toHaveAttribute('href', '/config/politicas')
    expect(screen.getByRole('link', { name: /Cargos extra/ })).toHaveAttribute(
      'href',
      '/config/cargos-extra',
    )
  })

  it('shows a section not built yet as a disabled card that says «Próximamente»', () => {
    const [built] = SETTINGS_SECTIONS
    render(
      <MemoryRouter>
        <SettingsGrid sections={[{ ...built!, id: 'pending', title: 'Reportes', path: null }]} />
      </MemoryRouter>,
    )

    expect(screen.queryByRole('link', { name: /Reportes/ })).not.toBeInTheDocument()
    expect(screen.getByText('Próximamente')).toBeInTheDocument()
    expect(screen.getByText('Reportes').closest('[aria-disabled="true"]')).toBeInTheDocument()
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
