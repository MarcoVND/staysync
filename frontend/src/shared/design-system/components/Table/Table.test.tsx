import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { Table, type TableColumn } from './Table'

interface RoomRow {
  id: number
  code: string
  rate: string
}

const COLUMNS: TableColumn<RoomRow>[] = [
  { id: 'code', header: 'Habitación', cell: (row) => row.code },
  { id: 'rate', header: 'Tarifa', cell: (row) => row.rate, align: 'end' },
]

const ROWS: RoomRow[] = [
  { id: 1, code: '101', rate: '$1,200.00' },
  { id: 2, code: '102', rate: '$1,350.00' },
]

describe('Table', () => {
  it('renders an accessible table with headers and rows', () => {
    render(<Table caption="Habitaciones" columns={COLUMNS} rows={ROWS} getRowId={(row) => row.id} />)

    const table = screen.getByRole('table', { name: 'Habitaciones' })
    expect(within(table).getAllByRole('columnheader').map((cell) => cell.textContent)).toEqual([
      'Habitación',
      'Tarifa',
    ])
    expect(within(table).getAllByRole('row')).toHaveLength(3)
    expect(within(table).getByRole('cell', { name: '$1,350.00' })).toBeInTheDocument()
  })

  it('adds the class of each row when asked, for example to dim inactive records', () => {
    render(
      <Table
        caption="Habitaciones"
        columns={COLUMNS}
        rows={ROWS}
        getRowId={(row) => row.id}
        rowClassName={(row) => (row.code === '102' ? 'muted' : undefined)}
      />,
    )

    expect(screen.getByRole('row', { name: /102/ })).toHaveClass('muted')
    expect(screen.getByRole('row', { name: /101/ })).not.toHaveClass('muted')
  })

  it('shows skeleton rows and announces loading instead of the data', () => {
    render(
      <Table caption="Habitaciones" columns={COLUMNS} rows={ROWS} getRowId={(row) => row.id} isLoading loadingRows={3} />,
    )

    expect(screen.getAllByTestId('loading-row')).toHaveLength(3)
    expect(screen.getByRole('table')).toHaveAttribute('aria-busy', 'true')
    expect(screen.getByRole('status')).toHaveTextContent('Cargando…')
    expect(screen.queryByText('101')).not.toBeInTheDocument()
  })

  it('renders the empty state slot when there are no rows', () => {
    render(
      <Table
        caption="Habitaciones"
        columns={COLUMNS}
        rows={[]}
        getRowId={(row) => row.id}
        emptyState={<p>Sin habitaciones</p>}
        pagination={{ page: 1, pageSize: 10, totalRows: 0, onPageChange: vi.fn() }}
      />,
    )

    expect(screen.getByText('Sin habitaciones')).toBeInTheDocument()
    expect(screen.queryByRole('navigation', { name: 'Paginación' })).not.toBeInTheDocument()
  })

  it('is controlled: pagination asks the parent to change page and page size', async () => {
    const onPageChange = vi.fn()
    const onPageSizeChange = vi.fn()
    render(
      <Table
        caption="Habitaciones"
        columns={COLUMNS}
        rows={ROWS}
        getRowId={(row) => row.id}
        pagination={{ page: 2, pageSize: 10, totalRows: 42, onPageChange, onPageSizeChange }}
      />,
    )
    const pagination = screen.getByRole('navigation', { name: 'Paginación' })
    expect(pagination).toHaveTextContent('Mostrando 11–20 de 42')
    expect(pagination).toHaveTextContent('Página 2 de 5')

    await userEvent.click(within(pagination).getByRole('button', { name: 'Siguiente' }))
    await userEvent.click(within(pagination).getByRole('button', { name: 'Anterior' }))
    await userEvent.selectOptions(within(pagination).getByRole('combobox', { name: 'Filas por página' }), '25')

    expect(onPageChange).toHaveBeenNthCalledWith(1, 3)
    expect(onPageChange).toHaveBeenNthCalledWith(2, 1)
    expect(onPageSizeChange).toHaveBeenCalledWith(25)
  })

  it('disables the buttons at the ends', () => {
    render(
      <Table
        caption="Habitaciones"
        columns={COLUMNS}
        rows={ROWS}
        getRowId={(row) => row.id}
        pagination={{ page: 1, pageSize: 10, totalRows: 2, onPageChange: vi.fn() }}
      />,
    )

    expect(screen.getByRole('button', { name: 'Anterior' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Siguiente' })).toBeDisabled()
  })
})
