import { BedDouble } from 'lucide-react'
import { useState } from 'react'

import {
  Button,
  Card,
  CardHeader,
  EmptyState,
  StatusBadge,
  Table,
  type RoomStatus,
  type TableColumn,
} from '../../../shared/design-system'
import { formatDateTime, formatMxn } from '../../../shared/format'
import { GallerySample, GallerySection } from '../GallerySection'

interface RoomRow {
  id: number
  code: string
  type: string
  status: RoomStatus
  rate: number
  updatedAt: string
}

const ALL_ROWS: RoomRow[] = Array.from({ length: 27 }, (_, index) => ({
  id: index + 1,
  code: String(101 + index),
  type: index % 3 === 0 ? 'Suite' : index % 2 === 0 ? 'Doble' : 'Sencilla',
  status: (['available', 'occupied', 'dirty', 'cleaning', 'out_of_service'] as const)[index % 5] ?? 'available',
  rate: 950 + (index % 4) * 275.5,
  updatedAt: `2026-03-01T${String(8 + (index % 12)).padStart(2, '0')}:30:00Z`,
}))

const COLUMNS: TableColumn<RoomRow>[] = [
  { id: 'code', header: 'Habitación', cell: (row) => row.code },
  { id: 'type', header: 'Tipo', cell: (row) => row.type },
  { id: 'status', header: 'Estado', cell: (row) => <StatusBadge kind="room" status={row.status} /> },
  { id: 'rate', header: 'Tarifa por noche', cell: (row) => formatMxn(row.rate), align: 'end' },
  { id: 'updatedAt', header: 'Actualizada', cell: (row) => formatDateTime(row.updatedAt, 'America/Mexico_City') },
]

export function DataSection() {
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(10)
  const pageRows = ALL_ROWS.slice((page - 1) * pageSize, page * pageSize)

  return (
    <>
      <GallerySection id="tabla" title="Tabla con paginación" description="Página y tamaño de página controlados por quien la usa.">
        <GallerySample label="Con datos">
          <div style={{ width: '100%' }}>
            <Table
              caption="Habitaciones del hotel"
              columns={COLUMNS}
              rows={pageRows}
              getRowId={(row) => row.id}
              pagination={{
                page,
                pageSize,
                totalRows: ALL_ROWS.length,
                onPageChange: setPage,
                onPageSizeChange: (size) => {
                  setPageSize(size)
                  setPage(1)
                },
              }}
            />
          </div>
        </GallerySample>
        <GallerySample label="Cargando">
          <div style={{ width: '100%' }}>
            <Table caption="Habitaciones (cargando)" columns={COLUMNS} rows={[]} getRowId={(row) => row.id} isLoading loadingRows={3} />
          </div>
        </GallerySample>
        <GallerySample label="Vacía">
          <div style={{ width: '100%' }}>
            <Table
              caption="Habitaciones (vacía)"
              columns={COLUMNS}
              rows={[]}
              getRowId={(row) => row.id}
              emptyState={
                <EmptyState
                  icon={BedDouble}
                  title="Aún no hay habitaciones"
                  description="Da de alta la primera habitación para empezar."
                  action={<Button>Nueva habitación</Button>}
                />
              }
            />
          </div>
        </GallerySample>
      </GallerySection>

      <GallerySection id="tarjeta" title="Tarjeta">
        <GallerySample label="Con encabezado y acciones">
          <div style={{ width: 'min(100%, 24rem)' }}>
            <Card>
              <CardHeader title="Llegadas de hoy" description="3 pendientes de check-in" actions={<Button variant="ghost">Ver todas</Button>} />
              <p>Habitación 101 · Ana López</p>
            </Card>
          </div>
        </GallerySample>
      </GallerySection>
    </>
  )
}
