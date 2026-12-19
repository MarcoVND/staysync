import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CircleAlert, HandCoins, LogOut, Plus, TriangleAlert } from 'lucide-react'
import { useState } from 'react'
import { useNavigate, useParams } from 'react-router'

import { ApiError, isConnectionError } from '../../shared/api'
import { useFallbackPolling } from '../../shared/realtime'
import {
  Button,
  EmptyState,
  PageHeader,
  PageState,
  Table,
  useToast,
  type TableColumn,
} from '../../shared/design-system'
import { formatCalendarDate, formatDateTime, formatMxn } from '../../shared/format'
import { Notice } from '../../shared/standalone'
import { availabilityQueryKeys } from '../availability/availability-api'
import { PaymentDialog } from '../payments/PaymentDialog'
import { PAYMENT_CONCEPT_LABELS, PAYMENT_METHOD_LABELS } from '../payments/payments-api'
import { BackLink } from './BackLink'
import { isBalanceDue } from './check-in-api'
import {
  checkOutQueryKeys,
  checkOutReservation,
  fetchAccountStatement,
  type AccountStatement,
  type LateCheckoutSuggestion,
} from './check-out-api'
import { addReservationCharge, type ReservationCharge } from './reservation-charges-api'
import type { ReservationCheckedOutState } from './reservation-modified-state'
import { detailPath } from './reservation-paths'
import {
  fetchReservation,
  reservationQueryKeys,
  type ReservationNight,
  type ReservationPayment,
  type ReservationRoom,
} from './reservations-api'
import styles from './CheckOutPage.module.css'

const GENERIC_FAILURE_MESSAGE =
  'No se pudo hacer el check-out. Inténtalo de nuevo en unos momentos.'

function retryUnlessRefused(failures: number, error: unknown): boolean {
  return !(error instanceof ApiError && error.status < 500) && failures < 2
}

const NIGHT_COLUMNS: TableColumn<ReservationNight>[] = [
  {
    id: 'night',
    header: 'Noche',
    cell: (night) => formatCalendarDate(night.night),
  },
  {
    id: 'rate',
    header: 'Tarifa',
    align: 'end',
    cell: (night) => formatMxn(night.room_rate),
  },
  {
    id: 'extra',
    header: 'Personas extra',
    align: 'end',
    cell: (night) =>
      night.extra_persons > 0
        ? `${String(night.extra_persons)} × ${formatMxn(night.extra_person_rate)}`
        : '—',
  },
  {
    id: 'total',
    header: 'Total',
    align: 'end',
    cell: (night) => formatMxn(night.total),
  },
]

const CHARGE_COLUMNS: TableColumn<ReservationCharge>[] = [
  { id: 'description', header: 'Cargo', cell: (charge) => charge.description },
  {
    id: 'room',
    header: 'Habitación',
    cell: (charge) => charge.room_code ?? 'Toda la estancia',
  },
  {
    id: 'quantity',
    header: 'Cantidad',
    align: 'end',
    cell: (charge) => charge.quantity,
  },
  {
    id: 'subtotal',
    header: 'Subtotal',
    align: 'end',
    cell: (charge) => formatMxn(charge.subtotal),
  },
]

function paymentColumns(timeZone: string): TableColumn<ReservationPayment>[] {
  return [
    {
      id: 'receipt',
      header: 'Comprobante',
      cell: (payment) => payment.receipt_number,
    },
    {
      id: 'concept',
      header: 'Concepto',
      cell: (payment) => PAYMENT_CONCEPT_LABELS[payment.concept],
    },
    {
      id: 'methods',
      header: 'Método',
      cell: (payment) =>
        payment.lines
          .map((line) => `${PAYMENT_METHOD_LABELS[line.method]} ${formatMxn(line.amount)}`)
          .join(', '),
    },
    {
      id: 'date',
      header: 'Fecha',
      cell: (payment) => formatDateTime(payment.created_at, timeZone),
    },
    {
      id: 'amount',
      header: 'Monto',
      align: 'end',
      cell: (payment) => formatMxn(payment.total),
    },
  ]
}

/**
 * `/reservaciones/:id/check-out` (HU-20, RF-28 to RF-30): the full account (lodging per night, extra
 * charges, payments with their methods), the late check-out suggestion with **Agregar** and
 * **Ignorar**, **Cobrar** for what is left and **Confirmar check-out**, enabled only at $0.
 */
export function Component() {
  const reservationId = Number(useParams().id)
  const isValidId = Number.isInteger(reservationId) && reservationId > 0

  const refetchInterval = useFallbackPolling()
  const reservation = useQuery({
    queryKey: reservationQueryKeys.detail(reservationId),
    refetchInterval,
    queryFn: () => fetchReservation(reservationId),
    enabled: isValidId,
    retry: retryUnlessRefused,
  })
  const detail = reservation.data

  if (!isValidId || (reservation.error instanceof ApiError && reservation.error.status === 404)) {
    return (
      <>
        <BackLink to="/reservaciones" label="Reservaciones" />
        <EmptyState
          title="No encontramos la reservación"
          description="Puede que ya no exista o que el enlace no sea correcto."
        />
      </>
    )
  }

  return (
    <PageState
      isLoading={reservation.isPending}
      isError={reservation.isError}
      onRetry={() => {
        void reservation.refetch()
      }}
      errorMessage="No pudimos cargar la reservación. Inténtalo de nuevo."
    >
      {detail &&
        (detail.allowed_actions.includes('check_out') ? (
          <CheckOut reservationId={detail.id} folio={detail.folio} />
        ) : (
          <>
            <BackLink to={detailPath(detail.id)} label={`Reservación ${detail.folio}`} />
            <EmptyState
              title="Esta reservación no puede hacer el check-out"
              description="Solo las reservaciones en estancia pueden hacer el check-out."
            />
          </>
        ))}
    </PageState>
  )
}

function CheckOut({ reservationId, folio }: { reservationId: number; folio: string }) {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { notify } = useToast()
  const [paymentOpen, setPaymentOpen] = useState(false)
  const [ignoredChargeTypeId, setIgnoredChargeTypeId] = useState<number | null>(null)

  const refetchInterval = useFallbackPolling()
  const statement = useQuery({
    queryKey: checkOutQueryKeys.statement(reservationId),
    refetchInterval,
    queryFn: () => fetchAccountStatement(reservationId),
    retry: retryUnlessRefused,
    // The account moves with every payment and charge: never reuse an old answer.
    staleTime: 0,
  })
  const account = statement.data

  const confirming = useMutation({
    mutationFn: () => checkOutReservation(reservationId),
    onSuccess: (checkedOut) => {
      void queryClient.invalidateQueries({
        queryKey: reservationQueryKeys.all,
      })
      void queryClient.invalidateQueries({
        queryKey: availabilityQueryKeys.all,
      })
      const state: ReservationCheckedOutState = {
        reservationCheckedOut: { roomCount: checkedOut.dirty_room_ids.length },
      }
      void navigate(detailPath(reservationId), { state })
    },
    onError: (error) => {
      // The account moved (a payment, a charge): show it as it is now.
      if (isBalanceDue(error) || (error instanceof ApiError && error.status === 409)) {
        void statement.refetch()
      }
    },
  })

  const addingLateCharge = useMutation({
    mutationFn: (suggestion: LateCheckoutSuggestion) =>
      addReservationCharge(reservationId, {
        extra_charge_type_id: suggestion.extra_charge_type_id,
        quantity: 1,
        unit_amount: suggestion.suggested_amount,
      }),
    onSuccess: async (charge) => {
      notify({
        title: `Se agregó el cargo «${charge.description}»`,
        description: `Subtotal ${formatMxn(charge.subtotal)} en la reservación ${folio}.`,
        tone: 'success',
      })
      await queryClient.invalidateQueries({
        queryKey: reservationQueryKeys.all,
      })
    },
    onError: () => {
      notify({
        title: 'No se pudo agregar el cargo',
        description: 'Revisa tu conexión e inténtalo de nuevo.',
        tone: 'danger',
      })
    },
  })

  const failure = confirming.error
  const submitError =
    failure === null
      ? null
      : isConnectionError(failure)
        ? 'No hay conexión con el servidor. Revisa tu red e inténtalo de nuevo.'
        : failure instanceof ApiError && failure.status === 409
          ? failure.message
          : GENERIC_FAILURE_MESSAGE

  const balanceDue = account ? Number(account.account.balance_due) : null
  const canConfirm = account !== undefined && balanceDue === 0 && !statement.isFetching
  const suggestion =
    account?.late_checkout_suggestion &&
    account.late_checkout_suggestion.extra_charge_type_id !== ignoredChargeTypeId
      ? account.late_checkout_suggestion
      : null

  return (
    <>
      <BackLink to={detailPath(reservationId)} label={`Reservación ${folio}`} />
      <PageHeader
        title={`Check-out de la reservación ${folio}`}
        description={
          account
            ? `Huésped: ${account.guest_name}. Revisa el estado de cuenta y cobra el saldo para cerrar la estancia.`
            : 'Revisa el estado de cuenta y cobra el saldo para cerrar la estancia.'
        }
      />
      <PageState
        isLoading={statement.isPending}
        isError={statement.isError}
        onRetry={() => {
          void statement.refetch()
        }}
        errorMessage="No pudimos cargar el estado de cuenta. Inténtalo de nuevo."
      >
        {account && (
          <div className={styles.layout}>
            {suggestion && (
              <Notice icon={CircleAlert} role="status" title="Salida tardía">
                {`La salida rebasa el horario del hotel. Cargo sugerido: ${suggestion.name}, ${formatMxn(suggestion.suggested_amount)}.`}
                <div className={styles.suggestionActions}>
                  <Button requiresConnection
                    icon={Plus}
                    loading={addingLateCharge.isPending}
                    onClick={() => {
                      addingLateCharge.mutate(suggestion)
                    }}
                  >
                    Agregar
                  </Button>
                  <Button
                    variant="secondary"
                    disabled={addingLateCharge.isPending}
                    onClick={() => {
                      setIgnoredChargeTypeId(suggestion.extra_charge_type_id)
                    }}
                  >
                    Ignorar
                  </Button>
                </div>
              </Notice>
            )}
            <Statement account={account} />
            <Balance
              account={account}
              onCollect={() => {
                setPaymentOpen(true)
              }}
            />
            {submitError && (
              <Notice
                icon={TriangleAlert}
                role="alert"
                tone="danger"
                title={isBalanceDue(failure) ? 'Falta cobrar el saldo' : undefined}
              >
                {submitError}
              </Notice>
            )}
            <div className={styles.footer}>
              <Button
                variant="secondary"
                disabled={confirming.isPending}
                onClick={() => void navigate(detailPath(reservationId))}
              >
                Cancelar
              </Button>
              <Button requiresConnection
                icon={LogOut}
                loading={confirming.isPending}
                disabled={!canConfirm}
                onClick={() => {
                  confirming.mutate()
                }}
              >
                Confirmar check-out
              </Button>
            </div>
          </div>
        )}
      </PageState>
      {account && (
        <PaymentDialog
          open={paymentOpen}
          onOpenChange={setPaymentOpen}
          reservation={{ id: reservationId, folio }}
          initialConcept="balance"
          suggestedAmount={account.account.balance_due}
          balanceDue={account.account.balance_due}
        />
      )}
    </>
  )
}

function Statement({ account }: { account: AccountStatement }) {
  return (
    <>
      <section className={styles.section} aria-labelledby="check-out-lodging">
        <h2 id="check-out-lodging" className={styles.sectionTitle}>
          Hospedaje
        </h2>
        <div className={styles.lodging}>
          {account.rooms.map((room) => (
            <RoomLodging key={room.id} room={room} />
          ))}
        </div>
      </section>
      <section className={styles.section} aria-labelledby="check-out-charges">
        <h2 id="check-out-charges" className={styles.sectionTitle}>
          Cargos extra
        </h2>
        <Table
          caption="Cargos extra de la reservación"
          columns={CHARGE_COLUMNS}
          rows={account.charges}
          getRowId={(charge) => charge.id}
          emptyState={<EmptyState title="Sin cargos extra" />}
        />
      </section>
      <section className={styles.section} aria-labelledby="check-out-payments">
        <h2 id="check-out-payments" className={styles.sectionTitle}>
          Pagos
        </h2>
        <Table
          caption="Pagos de la reservación"
          columns={paymentColumns(account.hotel_timezone)}
          rows={account.payments}
          getRowId={(payment) => payment.payment_id}
          emptyState={<EmptyState title="Sin pagos" />}
        />
      </section>
    </>
  )
}

function RoomLodging({ room }: { room: ReservationRoom }) {
  return (
    <div>
      <h3 className={styles.roomTitle}>
        {`Habitación ${room.room_code} · ${room.room_type_name}: ${formatMxn(room.total)}`}
      </h3>
      <Table
        caption={`Noches de la habitación ${room.room_code}`}
        columns={NIGHT_COLUMNS}
        rows={room.nights}
        getRowId={(night) => night.night}
        emptyState={<EmptyState title="Sin noches" />}
      />
    </div>
  )
}

function Balance({ account, onCollect }: { account: AccountStatement; onCollect: () => void }) {
  const { total, paid_total: paidTotal, balance_due: balanceDue } = account.account
  const owes = Number(balanceDue) > 0
  const credit = Number(balanceDue) < 0
  return (
    <section className={styles.section} aria-labelledby="check-out-balance">
      <h2 id="check-out-balance" className={styles.sectionTitle}>
        Saldo
      </h2>
      <div className={styles.balance}>
        <dl className={styles.figures} aria-live="polite">
          <div>
            <dt>Total</dt>
            <dd>{formatMxn(total)}</dd>
          </div>
          <div>
            <dt>Pagado</dt>
            <dd>{formatMxn(paidTotal)}</dd>
          </div>
          <div>
            <dt>Saldo</dt>
            <dd className={owes ? styles.owing : undefined}>{formatMxn(balanceDue)}</dd>
          </div>
        </dl>
        <div className={styles.balanceActions}>
          {owes && (
            <Button icon={HandCoins} onClick={onCollect}>
              Cobrar
            </Button>
          )}
          {!owes && !credit && (
            <p className={styles.settled}>
              El saldo está en $0.00: ya puedes confirmar el check-out.
            </p>
          )}
          {credit && (
            <p className={styles.settled}>
              La cuenta tiene un saldo a favor del huésped: ajústalo antes de cerrar la estancia.
            </p>
          )}
        </div>
      </div>
    </section>
  )
}
