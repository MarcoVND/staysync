import { useQuery } from '@tanstack/react-query'
import { History, ReceiptText } from 'lucide-react'
import { Link } from 'react-router'

import { ApiError } from '../../shared/api'
import {
  EmptyState,
  PageState,
  StatusBadge,
  Table,
  VisuallyHidden,
  type TableColumn,
} from '../../shared/design-system'
import { formatCalendarDate, formatDateTime, formatMxn } from '../../shared/format'
import {
  PAYMENT_CONCEPT_LABELS,
  PAYMENT_METHOD_LABELS,
  receiptPath,
} from '../payments/payments-api'
import { fetchReservationCharges, type ReservationCharge } from './reservation-charges-api'
import {
  fetchStatusHistory,
  reservationQueryKeys,
  type ReservationDetail,
  type ReservationNight,
  type ReservationPayment,
  type ReservationRoom,
  type StatusChange,
} from './reservations-api'
import styles from './ReservationDetailTabs.module.css'

const SYSTEM_AUTHOR = 'Sistema'

function nightLabel(night: ReservationNight): string {
  const extra =
    night.extra_persons > 0
      ? ` (incluye ${String(night.extra_persons)} persona${night.extra_persons === 1 ? '' : 's'} extra)`
      : ''
  return `${formatCalendarDate(night.night)}: ${formatMxn(night.total)}${extra}`
}

const ROOM_COLUMNS: TableColumn<ReservationRoom>[] = [
  {
    id: 'room',
    header: 'Habitación',
    cell: (room) => (
      <>
        <strong>{room.room_code}</strong>
        {room.released_at !== null && <span className={styles.released}>Liberada</span>}
      </>
    ),
  },
  { id: 'type', header: 'Tipo', cell: (room) => room.room_type_name },
  { id: 'location', header: 'Locación', cell: (room) => room.location_name },
  {
    id: 'dates',
    header: 'Fechas',
    cell: (room) =>
      `${formatCalendarDate(room.check_in_date)} – ${formatCalendarDate(room.check_out_date)}`,
  },
  { id: 'guests', header: 'Personas', align: 'end', cell: (room) => room.guests_count },
  {
    id: 'nights',
    header: 'Noches',
    cell: (room) => (
      <details>
        <summary>{`${String(room.nights.length)} noche${room.nights.length === 1 ? '' : 's'}`}</summary>
        <ul className={styles.nights}>
          {room.nights.map((night) => (
            <li key={night.night}>{nightLabel(night)}</li>
          ))}
        </ul>
      </details>
    ),
  },
  { id: 'total', header: 'Total', align: 'end', cell: (room) => formatMxn(room.total) },
]

/** «Habitaciones»: each room with its type, location, dates, people and the nights with their frozen price. */
export function RoomsTab({ reservation }: { reservation: ReservationDetail }) {
  return (
    <Table
      caption="Habitaciones de la reservación"
      columns={ROOM_COLUMNS}
      rows={reservation.rooms}
      getRowId={(room) => room.id}
      emptyState={<EmptyState title="Sin habitaciones" />}
    />
  )
}

/** The extra charges of the stay (HU-19): what, for which room, how many, who added them and when. */
function ChargesTable({ reservationId, timeZone }: { reservationId: number; timeZone: string }) {
  const charges = useQuery({
    queryKey: reservationQueryKeys.charges(reservationId),
    queryFn: () => fetchReservationCharges(reservationId),
    retry: (failures, error) => !(error instanceof ApiError && error.status < 500) && failures < 2,
  })
  const columns: TableColumn<ReservationCharge>[] = [
    { id: 'description', header: 'Cargo', cell: (charge) => charge.description },
    { id: 'room', header: 'Habitación', cell: (charge) => charge.room_code ?? 'Toda la estancia' },
    { id: 'quantity', header: 'Cantidad', align: 'end', cell: (charge) => charge.quantity },
    { id: 'unit', header: 'Unitario', align: 'end', cell: (charge) => formatMxn(charge.unit_amount) },
    { id: 'subtotal', header: 'Subtotal', align: 'end', cell: (charge) => formatMxn(charge.subtotal) },
    { id: 'author', header: 'Registró', cell: (charge) => charge.created_by_name },
    { id: 'date', header: 'Fecha', cell: (charge) => formatDateTime(charge.created_at, timeZone) },
  ]
  return (
    <PageState
      isLoading={charges.isLoading}
      isError={charges.isError}
      onRetry={() => {
        void charges.refetch()
      }}
      errorMessage="No pudimos cargar los cargos extra. Inténtalo de nuevo."
    >
      <Table
        caption="Cargos extra de la reservación"
        columns={columns}
        rows={charges.data ?? []}
        getRowId={(charge) => charge.id}
        emptyState={
          <EmptyState
            icon={ReceiptText}
            title="Sin cargos extra"
            description="Los cargos que agregues durante la estancia aparecerán aquí."
          />
        }
      />
    </PageState>
  )
}

/** «Estado de cuenta»: what is owed and paid, the extra charges and the payments with a link to each receipt. */
export function AccountTab({
  reservation,
  timeZone,
}: {
  reservation: ReservationDetail
  timeZone: string
}) {
  const { account } = reservation
  const paymentColumns: TableColumn<ReservationPayment>[] = [
    {
      id: 'receipt',
      header: 'Comprobante',
      cell: (payment) => (
        <Link to={receiptPath(payment.payment_id)} className={styles.link}>
          {payment.receipt_number}
        </Link>
      ),
    },
    { id: 'concept', header: 'Concepto', cell: (payment) => PAYMENT_CONCEPT_LABELS[payment.concept] },
    {
      id: 'methods',
      header: 'Método',
      cell: (payment) => payment.methods.map((method) => PAYMENT_METHOD_LABELS[method]).join(', '),
    },
    { id: 'date', header: 'Fecha', cell: (payment) => formatDateTime(payment.created_at, timeZone) },
    { id: 'amount', header: 'Monto', align: 'end', cell: (payment) => formatMxn(payment.total) },
  ]

  return (
    <div className={styles.account}>
      <dl className={styles.totals}>
        <div>
          <dt>Hospedaje</dt>
          <dd>{formatMxn(account.lodging_total)}</dd>
        </div>
        <div>
          <dt>Cargos extra</dt>
          <dd>{formatMxn(account.charges_total)}</dd>
        </div>
        <div>
          <dt>Total</dt>
          <dd>{formatMxn(account.total)}</dd>
        </div>
        <div>
          <dt>{`Anticipo requerido (${String(Number(reservation.deposit_percentage))} %)`}</dt>
          <dd>{formatMxn(account.deposit_required)}</dd>
        </div>
        <div>
          <dt>Pagado</dt>
          <dd>{formatMxn(account.paid_total)}</dd>
        </div>
        <div>
          <dt>Saldo</dt>
          <dd className={Number(account.balance_due) > 0 ? styles.owing : undefined}>
            {formatMxn(account.balance_due)}
          </dd>
        </div>
      </dl>
      <ChargesTable reservationId={reservation.id} timeZone={timeZone} />
      <Table
        caption="Pagos de la reservación"
        columns={paymentColumns}
        rows={reservation.payments}
        getRowId={(payment) => payment.payment_id}
        emptyState={
          <EmptyState
            icon={ReceiptText}
            title="Sin pagos"
            description="Los cobros de esta reservación aparecerán aquí."
          />
        }
      />
    </div>
  )
}

/** «Historial de estados»: every change with its author («Sistema» for the automatic ones) and its reason. */
export function StatusHistoryTab({
  reservationId,
  timeZone,
}: {
  reservationId: number
  timeZone: string
}) {
  const history = useQuery({
    queryKey: reservationQueryKeys.history(reservationId),
    queryFn: () => fetchStatusHistory(reservationId),
    retry: (failures, error) => !(error instanceof ApiError && error.status < 500) && failures < 2,
  })

  const columns: TableColumn<StatusChange>[] = [
    { id: 'date', header: 'Fecha', cell: (change) => formatDateTime(change.changed_at, timeZone) },
    {
      id: 'change',
      header: 'Cambio',
      cell: (change) => (
        <span className={styles.change}>
          {change.from_status !== null && (
            <>
              <StatusBadge kind="reservation" status={change.from_status} />
              <span aria-hidden="true">→</span>
              <VisuallyHidden>a</VisuallyHidden>
            </>
          )}
          <StatusBadge kind="reservation" status={change.to_status} />
          {change.is_rollback && <span className={styles.rollback}>Regreso de estado</span>}
        </span>
      ),
    },
    {
      id: 'author',
      header: 'Autor',
      cell: (change) => (change.is_system ? SYSTEM_AUTHOR : (change.changed_by_name ?? '—')),
    },
    { id: 'reason', header: 'Motivo', cell: (change) => change.reason ?? '—' },
  ]

  return (
    <PageState
      isLoading={history.isLoading}
      isError={history.isError}
      onRetry={() => {
        void history.refetch()
      }}
      errorMessage="No pudimos cargar el historial. Inténtalo de nuevo."
    >
      <Table
        caption="Historial de estados"
        columns={columns}
        rows={history.data ?? []}
        getRowId={(change) => change.id}
        emptyState={<EmptyState icon={History} title="Sin cambios de estado" />}
      />
    </PageState>
  )
}
