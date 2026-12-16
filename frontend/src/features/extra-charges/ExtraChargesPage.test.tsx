import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { hotelSessionStore } from '../../shared/auth'
import {
  apiFailure,
  mockApi,
  signInAsManager,
  type RequestHandler,
} from '../../shared/testing/api-test-helpers'
import { Component as ExtraChargesPage, SYSTEM_CHARGE_LABEL } from './ExtraChargesPage'
import {
  EXTRA_CHARGE_CREATED_MESSAGE,
  EXTRA_CHARGE_UPDATED_MESSAGE,
} from './ExtraChargePanel'
import type { ExtraCharge } from './extra-charges-api'
import {
  extraChargeSummary,
  renderWithProviders,
  SYSTEM_CHARGES,
} from './extra-charges-test-helpers'

const BREAKFAST = extraChargeSummary({ id: 1, name: 'Desayuno', suggested_amount: '1250.5' })
const OLD = extraChargeSummary({ id: 2, name: 'Antiguo', is_active: false })
const TAKEN_MESSAGE = 'Ya existe un cargo extra con ese nombre'

function rowOf(name: string): HTMLElement {
  return screen.getByRole('row', { name: new RegExp(name) })
}

/** A catalog API whose charges change when a PATCH is called, like the real one. */
function statefulApi(initial: ExtraCharge[], onWrite?: RequestHandler) {
  let charges = initial
  return mockApi((path, init) => {
    if (init?.method === 'POST' || init?.method === 'PATCH') {
      if (onWrite) return onWrite(path, init)
      const target = /^\/cargos-extra\/(\d+)$/.exec(path)
      const changes = init.body as Partial<ExtraCharge>
      charges = charges.map((charge) =>
        charge.id === Number(target?.[1]) ? { ...charge, ...changes } : charge,
      )
      return charges.find((charge) => charge.id === Number(target?.[1]))
    }
    return charges
  })
}

describe('ExtraChargesPage list', () => {
  beforeEach(() => {
    signInAsManager()
  })
  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  it('asks for every charge, the inactive ones included, and shows the columns of the list', async () => {
    const api = mockApi(() => [...SYSTEM_CHARGES, BREAKFAST, OLD])

    renderWithProviders(<ExtraChargesPage />)

    expect(screen.getByRole('heading', { level: 1, name: 'Cargos extra' })).toBeInTheDocument()
    await screen.findByText('Desayuno')
    expect(api).toHaveBeenCalledWith('/cargos-extra?include_inactive=true')
    expect(screen.getAllByRole('columnheader').map((header) => header.textContent)).toEqual([
      'Nombre',
      'Monto sugerido',
      'Estado',
      'Acciones',
    ])
    expect(within(rowOf('Desayuno')).getByText('$1,250.50')).toBeInTheDocument()
    expect(within(rowOf('Desayuno')).getByText('Activo')).toBeInTheDocument()
    expect(within(rowOf('Antiguo')).getByText('Inactivo')).toBeInTheDocument()
  })

  it('marks the system charges «Del sistema» and only those', async () => {
    mockApi(() => [...SYSTEM_CHARGES, BREAKFAST])
    renderWithProviders(<ExtraChargesPage />)
    await screen.findByText('Desayuno')

    for (const name of ['Daños', 'Mascota', 'Persona adicional', 'Salida tardía']) {
      expect(within(rowOf(name)).getByText(SYSTEM_CHARGE_LABEL)).toBeInTheDocument()
    }
    expect(within(rowOf('Desayuno')).queryByText(SYSTEM_CHARGE_LABEL)).not.toBeInTheDocument()
  })

  it('links back to the Configuración hub', async () => {
    mockApi(() => SYSTEM_CHARGES)
    renderWithProviders(<ExtraChargesPage />)
    await screen.findByText('Mascota')

    const breadcrumb = screen.getByRole('navigation', { name: 'Ruta de navegación' })
    expect(within(breadcrumb).getByRole('link', { name: 'Configuración' })).toHaveAttribute(
      'href',
      '/configuracion',
    )
    expect(within(breadcrumb).getByText('Cargos extra')).toHaveAttribute('aria-current', 'page')
  })

  it('filters by status', async () => {
    mockApi(() => [BREAKFAST, OLD])
    renderWithProviders(<ExtraChargesPage />)
    await screen.findByText('Desayuno')

    await userEvent.selectOptions(screen.getByLabelText('Estado'), 'Inactivos')

    expect(screen.queryByText('Desayuno')).not.toBeInTheDocument()
    expect(screen.getByText('Antiguo')).toBeInTheDocument()
  })

  it('says so when the filter hides every charge, and invites to create the first one when there are none', async () => {
    mockApi(() => [BREAKFAST])
    const { unmount } = renderWithProviders(<ExtraChargesPage />)
    await screen.findByText('Desayuno')
    await userEvent.selectOptions(screen.getByLabelText('Estado'), 'Inactivos')
    expect(await screen.findByText('Ningún cargo coincide con el filtro')).toBeInTheDocument()
    unmount()

    vi.restoreAllMocks()
    mockApi(() => [])
    renderWithProviders(<ExtraChargesPage />)
    expect(await screen.findByText('Aún no hay cargos extra')).toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: 'Nuevo cargo' })).toHaveLength(2)
  })

  it('shows an error with «Reintentar» that loads again', async () => {
    let fail = true
    mockApi(() => {
      if (fail) throw apiFailure(500, 'internal_error', 'Ocurrió un error inesperado')
      return [BREAKFAST]
    })
    renderWithProviders(<ExtraChargesPage />)

    const retry = await screen.findByRole('button', { name: 'Reintentar' })
    fail = false
    await userEvent.click(retry)

    expect(await screen.findByText('Desayuno')).toBeInTheDocument()
  })

  it('gives each action an icon button with its full accessible name', async () => {
    mockApi(() => [BREAKFAST, OLD])
    renderWithProviders(<ExtraChargesPage />)
    await screen.findByText('Desayuno')

    expect(within(rowOf('Desayuno')).getByRole('button', { name: 'Editar Desayuno' })).toBeVisible()
    expect(within(rowOf('Desayuno')).getByRole('button', { name: 'Desactivar Desayuno' })).toBeVisible()
    expect(within(rowOf('Antiguo')).getByRole('button', { name: 'Reactivar Antiguo' })).toBeVisible()
    expect(within(rowOf('Antiguo')).queryByRole('button', { name: /Desactivar/ })).not.toBeInTheDocument()
  })
})

describe('ExtraChargePanel: create and edit (the same form)', () => {
  beforeEach(() => {
    signInAsManager()
  })
  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  async function openCreatePanel() {
    renderWithProviders(<ExtraChargesPage />)
    await screen.findByText('Desayuno')
    await userEvent.click(screen.getAllByRole('button', { name: 'Nuevo cargo' })[0]!)
    return within(await screen.findByRole('dialog', { name: 'Nuevo cargo extra' }))
  }

  async function openEditPanel(name: string) {
    renderWithProviders(<ExtraChargesPage />)
    await screen.findByText('Desayuno')
    await userEvent.click(screen.getByRole('button', { name: `Editar ${name}` }))
    return within(await screen.findByRole('dialog', { name: 'Editar cargo extra' }))
  }

  it('asks for the name and the amount on submit', async () => {
    const api = statefulApi([BREAKFAST])
    const panel = await openCreatePanel()
    await userEvent.clear(panel.getByLabelText(/^Monto sugerido/))

    await userEvent.click(panel.getByRole('button', { name: 'Crear cargo' }))

    expect(await panel.findByText('Escribe el nombre del cargo')).toBeInTheDocument()
    expect(panel.getByText('Escribe el monto sugerido')).toBeInTheDocument()
    expect(api).not.toHaveBeenCalledWith('/cargos-extra', expect.objectContaining({ method: 'POST' }))
  })

  it('validates live: a negative amount or more than two decimals are errors while typing', async () => {
    statefulApi([BREAKFAST])
    const panel = await openCreatePanel()
    const user = userEvent.setup()

    await user.clear(panel.getByLabelText(/^Monto sugerido/))
    await user.type(panel.getByLabelText(/^Monto sugerido/), '-5')
    expect(await panel.findByText('El monto sugerido no puede ser negativo')).toBeInTheDocument()
    await user.clear(panel.getByLabelText(/^Monto sugerido/))
    await user.type(panel.getByLabelText(/^Monto sugerido/), '10.123')
    expect(await panel.findByText('Usa máximo 2 decimales')).toBeInTheDocument()
  })

  it('creates the charge with the amount as a decimal string and refreshes the list', async () => {
    const api = statefulApi([BREAKFAST], () => extraChargeSummary({ id: 9, name: 'Spa' }))
    const panel = await openCreatePanel()
    const user = userEvent.setup()
    await user.type(panel.getByLabelText(/^Nombre/), '  Spa ')
    await user.clear(panel.getByLabelText(/^Monto sugerido/))
    await user.type(panel.getByLabelText(/^Monto sugerido/), '199.50')

    await user.click(panel.getByRole('button', { name: 'Crear cargo' }))

    expect(await screen.findByText(EXTRA_CHARGE_CREATED_MESSAGE)).toBeInTheDocument()
    expect(api).toHaveBeenCalledWith('/cargos-extra', {
      method: 'POST',
      body: { name: 'Spa', suggested_amount: '199.50' },
    })
    await waitFor(() => {
      expect(screen.queryByRole('dialog', { name: 'Nuevo cargo extra' })).not.toBeInTheDocument()
    })
  })

  it('shows the 409 about a repeated name next to the name field and keeps the panel open', async () => {
    statefulApi([BREAKFAST], () => {
      throw apiFailure(409, 'extra_charge_name_unavailable', TAKEN_MESSAGE, { name: [TAKEN_MESSAGE] })
    })
    const panel = await openCreatePanel()
    await userEvent.type(panel.getByLabelText(/^Nombre/), 'desayuno')

    await userEvent.click(panel.getByRole('button', { name: 'Crear cargo' }))

    await waitFor(() => {
      expect(panel.getByLabelText(/^Nombre/)).toHaveAccessibleDescription(TAKEN_MESSAGE)
    })
    expect(panel.getByLabelText(/^Nombre/)).toBeInvalid()
    expect(screen.getByRole('dialog', { name: 'Nuevo cargo extra' })).toBeInTheDocument()
  })

  it('tells when the charge could not be created for another reason', async () => {
    statefulApi([BREAKFAST], () => {
      throw apiFailure(500, 'internal_error', 'Ocurrió un error inesperado')
    })
    const panel = await openCreatePanel()
    await userEvent.type(panel.getByLabelText(/^Nombre/), 'Spa')

    await userEvent.click(panel.getByRole('button', { name: 'Crear cargo' }))

    expect(await screen.findByText('No se pudo crear el cargo extra')).toBeInTheDocument()
  })

  it('opens an edit with the saved values and saves the changes with a PATCH', async () => {
    const api = statefulApi([BREAKFAST])
    const panel = await openEditPanel('Desayuno')
    expect(panel.getByLabelText(/^Nombre/)).toHaveValue('Desayuno')
    expect(panel.getByLabelText(/^Monto sugerido/)).toHaveValue('1250.5')
    const user = userEvent.setup()
    await user.clear(panel.getByLabelText(/^Monto sugerido/))
    await user.type(panel.getByLabelText(/^Monto sugerido/), '90')

    await user.click(panel.getByRole('button', { name: 'Guardar cambios' }))

    expect(await screen.findByText(EXTRA_CHARGE_UPDATED_MESSAGE)).toBeInTheDocument()
    expect(api).toHaveBeenCalledWith('/cargos-extra/1', {
      method: 'PATCH',
      body: { name: 'Desayuno', suggested_amount: '90' },
    })
  })

  it('explains that a system charge can be renamed and repriced but not deactivated', async () => {
    statefulApi([...SYSTEM_CHARGES, BREAKFAST])
    renderWithProviders(<ExtraChargesPage />)
    await screen.findByText('Desayuno')

    await userEvent.click(screen.getByRole('button', { name: 'Editar Salida tardía' }))

    const panel = within(await screen.findByRole('dialog', { name: 'Editar cargo extra' }))
    expect(panel.getByText(/Es un cargo del sistema/)).toBeInTheDocument()
    expect(panel.getByLabelText(/^Nombre/)).toHaveValue('Salida tardía')
  })

  it('opens with the defaults for «Nuevo cargo» after editing one', async () => {
    statefulApi([BREAKFAST])
    const panel = await openEditPanel('Desayuno')
    await userEvent.click(panel.getByRole('button', { name: 'Cancelar' }))
    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    })

    await userEvent.click(screen.getAllByRole('button', { name: 'Nuevo cargo' })[0]!)

    const created = within(await screen.findByRole('dialog', { name: 'Nuevo cargo extra' }))
    expect(created.getByLabelText(/^Nombre/)).toHaveValue('')
    expect(created.getByLabelText(/^Monto sugerido/)).toHaveValue('0')
  })
})

describe('deactivating and reactivating extra charges', () => {
  beforeEach(() => {
    signInAsManager()
  })
  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  async function openDeactivateDialog(name: string) {
    renderWithProviders(<ExtraChargesPage />)
    await screen.findByText('Desayuno')
    await userEvent.click(screen.getByRole('button', { name: `Desactivar ${name}` }))
    return within(await screen.findByRole('dialog', { name: 'Desactivar cargo extra' }))
  }

  it('explains why there is no delete and that the system charges stay', async () => {
    statefulApi([BREAKFAST])

    const dialog = await openDeactivateDialog('Desayuno')

    expect(dialog.getByText(/Los cargos no se eliminan/)).toBeInTheDocument()
    expect(dialog.getByText(/No hay opción de eliminar/)).toBeInTheDocument()
    expect(dialog.getByText(/no se pueden desactivar/)).toBeInTheDocument()
  })

  it('deactivates a charge of the hotel and refreshes the list', async () => {
    const api = statefulApi([BREAKFAST])
    const dialog = await openDeactivateDialog('Desayuno')

    await userEvent.click(dialog.getByRole('button', { name: 'Desactivar' }))

    expect(await screen.findByText('Cargo extra desactivado')).toBeInTheDocument()
    expect(api).toHaveBeenCalledWith('/cargos-extra/1', { method: 'PATCH', body: { is_active: false } })
    expect(await within(rowOf('Desayuno')).findByText('Inactivo')).toBeInTheDocument()
  })

  it('shows the 409 of a system charge inside the dialog and keeps it active', async () => {
    const api = statefulApi([...SYSTEM_CHARGES, BREAKFAST], () => {
      throw apiFailure(
        409,
        'extra_charge_is_system',
        'Los cargos del sistema no se pueden desactivar',
      )
    })
    renderWithProviders(<ExtraChargesPage />)
    await screen.findByText('Desayuno')
    await userEvent.click(screen.getByRole('button', { name: 'Desactivar Salida tardía' }))
    const dialog = within(await screen.findByRole('dialog', { name: 'Desactivar cargo extra' }))

    await userEvent.click(dialog.getByRole('button', { name: 'Desactivar' }))

    expect(
      await dialog.findByText('Los cargos del sistema no se pueden desactivar'),
    ).toBeInTheDocument()
    expect(api).toHaveBeenCalledWith('/cargos-extra/13', { method: 'PATCH', body: { is_active: false } })
    expect(screen.queryByText('Cargo extra desactivado')).not.toBeInTheDocument()
    // The page behind the modal is hidden from the accessibility tree while it is open.
    const lateRow = screen.getByRole('row', { name: /Salida tardía/, hidden: true })
    expect(within(lateRow).getByText('Activo')).toBeInTheDocument()
  })

  it('does nothing when the manager cancels', async () => {
    const api = statefulApi([BREAKFAST])
    const dialog = await openDeactivateDialog('Desayuno')

    await userEvent.click(dialog.getByRole('button', { name: 'Cancelar' }))

    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    })
    expect(api).not.toHaveBeenCalledWith('/cargos-extra/1', expect.anything())
  })

  it('tells when it could not be deactivated for another reason', async () => {
    statefulApi([BREAKFAST], () => {
      throw apiFailure(500, 'internal_error', 'Ocurrió un error')
    })
    const dialog = await openDeactivateDialog('Desayuno')

    await userEvent.click(dialog.getByRole('button', { name: 'Desactivar' }))

    expect(await screen.findByText('No se pudo desactivar el cargo extra')).toBeInTheDocument()
  })

  it('reactivates with one click, no confirmation', async () => {
    const api = statefulApi([OLD])
    renderWithProviders(<ExtraChargesPage />)
    await screen.findByText('Antiguo')

    await userEvent.click(screen.getByRole('button', { name: 'Reactivar Antiguo' }))

    expect(await screen.findByText('Cargo extra reactivado')).toBeInTheDocument()
    expect(api).toHaveBeenCalledWith('/cargos-extra/2', { method: 'PATCH', body: { is_active: true } })
    expect(await within(rowOf('Antiguo')).findByText('Activo')).toBeInTheDocument()
  })
})
