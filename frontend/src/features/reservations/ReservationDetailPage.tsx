import { useQuery } from '@tanstack/react-query'
import {
  ArrowLeft,
  Ban,
  CircleCheck,
  CalendarClock,
  Clock,
  HandCoins,
  LogIn,
  LogOut,
  Pencil,
  Plus,
  TriangleAlert,
  Undo2,
  UserX,
} from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useLocation, useNavigate, useParams, useSearchParams } from 'react-router'

import { ApiError } from '../../shared/api'
import { useFallbackPolling } from '../../shared/realtime'
import {
  Button,
  EmptyState,
  PageState,
  StatusBadge,
} from '../../shared/design-system'
import { formatDateTime, formatMxn } from '../../shared/format'
import { Notice } from '../../shared/standalone'
import { PaymentDialog } from '../payments/PaymentDialog'
import type {
  ReservationCheckedInState,
  ReservationModifiedState,
  ReservationRescheduledState,
} from './reservation-modified-state'
import { formatTimeLeft, useNow } from './hold-countdown'
import { AccountTab, RoomsTab, StatusHistoryTab } from './ReservationDetailTabs'
import {
  fetchReservation,
  reservationQueryKeys,
  SOURCE_LABELS,
  type ReservationDetail,
} from './reservations-api'
import { AddChargeDialog } from './AddChargeDialog'
import { CancelReservationDialog } from './CancelReservationDialog'
import { MarkNoShowDialog } from './MarkNoShowDialog'
import { RollbackStatusDialog } from './RollbackStatusDialog'
import { SentEmailsTab } from './SentEmailsTab'
import { Tabs } from './Tabs'
import styles from './ReservationDetailPage.module.css'

const LIST_PATH = '/reservaciones'
const REGISTER_DEPOSIT_PARAM = 'registrar-anticipo'
const EXPIRED_LABEL = 'El apartado venció'
const MODIFIED_MESSAGE = 'La reservación se modificó.'
const RESCHEDULED_MESSAGE =
  'La reservación se reprogramó y el anticipo pagado se trasladó a las nuevas fechas.'
const GUEST_NOTIFIED_MESSAGE = ' Se avisó al huésped por correo.'
const GUEST_NOT_NOTIFIED_MESSAGE = ' El huésped no tiene correo: avísale por otro medio.'

/** The notice the edit (HU-15) or reschedule (HU-17) screen leaves in the navigation state when it saves. */
function changeNotice(state: unknown): { message: string; guestNotified: boolean } | null {
  if (typeof state !== 'object' || state === null) return null
  if ('reservationModified' in state) {
    const { reservationModified } = state as ReservationModifiedState
    return typeof reservationModified.guestNotified === 'boolean'
      ? { message: MODIFIED_MESSAGE, guestNotified: reservationModified.guestNotified }
      : null
  }
  if ('reservationRescheduled' in state) {
    const { reservationRescheduled } = state as ReservationRescheduledState
    return typeof reservationRescheduled.guestNotified === 'boolean'
      ? { message: RESCHEDULED_MESSAGE, guestNotified: reservationRescheduled.guestNotified }
      : null
  }
  return null
}

const CHECKED_IN_MESSAGE =
  'Check-in completado: la reservación está En estancia y sus habitaciones, Ocupadas.'

/** The notice the check-in screen (HU-18) leaves in the navigation state when it completes. */
function checkedInNotice(state: unknown): { additionalCharge: string } | null {
  if (typeof state !== 'object' || state === null || !('reservationCheckedIn' in state)) return null
  const { reservationCheckedIn } = state as ReservationCheckedInState
  return typeof reservationCheckedIn.additionalCharge === 'string' ? reservationCheckedIn : null
}

const CHECKED_OUT_MESSAGE =
  'Check-out completado: la reservación está Finalizada, las habitaciones quedaron Sucias y limpieza tiene su tarea pendiente.'

/** The notice the check-out screen (HU-20) leaves in the navigation state when it completes. */
function checkedOutNotice(state: unknown): boolean {
  return typeof state === 'object' && state !== null && 'reservationCheckedOut' in state
}

/** The deposit still to cover, never negative. */
function pendingDeposit(reservation: ReservationDetail): string {
  const pending = Number(reservation.account.deposit_required) - Number(reservation.account.paid_total)
  return Math.max(pending, 0).toFixed(2)
}

/**
 * `/reservaciones/:id`: the reservation, the actions its status allows (the API says which, the
 * screen shows only those it can do) and the tabs Habitaciones, Estado de cuenta, Historial de
 * estados and Correos enviados (HU-14). `?registrar-anticipo=1` opens the payment dialog.
 */
export function Component() {
  const reservationId = Number(useParams().id)
  const isValidId = Number.isInteger(reservationId) && reservationId > 0
  const [searchParams, setSearchParams] = useSearchParams()
  const [paymentOpenedByHand, setPaymentOpenedByHand] = useState(false)
  const [rollbackOpen, setRollbackOpen] = useState(false)
  const [cancelOpen, setCancelOpen] = useState(false)
  const [noShowOpen, setNoShowOpen] = useState(false)
  const [addChargeOpen, setAddChargeOpen] = useState(false)
  const locationState = useLocation().state as unknown
  const modified = changeNotice(locationState)
  const checkedIn = checkedInNotice(locationState)
  const checkedOut = checkedOutNotice(locationState)
  const navigate = useNavigate()

  const refetchInterval = useFallbackPolling()
  const reservation = useQuery({
    queryKey: reservationQueryKeys.detail(reservationId),
    refetchInterval,
    queryFn: () => fetchReservation(reservationId),
    enabled: isValidId,
    retry: (failures, error) => !(error instanceof ApiError && error.status < 500) && failures < 2,
  })
  const detail = reservation.data

  // The success screen of the wizard asks to register the deposit: the dialog opens by itself and
  // the request leaves the URL when it closes (or right away when the status no longer allows it).
  const wantsDeposit = searchParams.has(REGISTER_DEPOSIT_PARAM)
  const canRegisterPayment = detail?.allowed_actions.includes('register_payment') ?? false
  const paymentOpen = paymentOpenedByHand || (wantsDeposit && canRegisterPayment)

  function dropDepositRequest() {
    const rest = new URLSearchParams(searchParams)
    rest.delete(REGISTER_DEPOSIT_PARAM)
    setSearchParams(rest, { replace: true })
  }

  function onPaymentOpenChange(open: boolean) {
    setPaymentOpenedByHand(open)
    if (!open && wantsDeposit) dropDepositRequest()
  }

  useEffect(() => {
    if (wantsDeposit && detail !== undefined && !canRegisterPayment) {
      const rest = new URLSearchParams(searchParams)
      rest.delete(REGISTER_DEPOSIT_PARAM)
      setSearchParams(rest, { replace: true })
    }
  }, [wantsDeposit, detail, canRegisterPayment, searchParams, setSearchParams])

  const notFound =
    !isValidId || (reservation.error instanceof ApiError && reservation.error.status === 404)

  if (notFound) {
    return (
      <>
        <BackLink />
        <EmptyState
          title="No encontramos la reservación"
          description="Puede que ya no exista o que el enlace no sea correcto."
        />
      </>
    )
  }

  return (
    <>
      <BackLink />
      <PageState
        isLoading={reservation.isPending}
        isError={reservation.isError}
        onRetry={() => {
          void reservation.refetch()
        }}
        errorMessage="No pudimos cargar la reservación. Inténtalo de nuevo."
      >
        {detail && (
          <>
            {modified && (
              <Notice
                icon={modified.guestNotified ? CircleCheck : TriangleAlert}
                tone={modified.guestNotified ? 'success' : 'warning'}
                role="status"
              >
                {modified.message +
                  (modified.guestNotified ? GUEST_NOTIFIED_MESSAGE : GUEST_NOT_NOTIFIED_MESSAGE)}
              </Notice>
            )}
            {checkedIn && (
              <Notice icon={CircleCheck} tone="success" role="status">
                {CHECKED_IN_MESSAGE +
                  (Number(checkedIn.additionalCharge) > 0
                    ? ` Se agregó el cargo por persona extra de ${formatMxn(checkedIn.additionalCharge)}.`
                    : '')}
              </Notice>
            )}
            {checkedOut && (
              <Notice icon={CircleCheck} tone="success" role="status">
                {CHECKED_OUT_MESSAGE}
              </Notice>
            )}
            <ReservationHeader
              reservation={detail}
              onCheckOut={() => {
                void navigate(`/reservaciones/${String(detail.id)}/check-out`)
              }}
              onCheckIn={() => {
                void navigate(`/reservaciones/${String(detail.id)}/check-in`)
              }}
              onRegisterPayment={() => {
                setPaymentOpenedByHand(true)
              }}
              onAddCharge={() => {
                setAddChargeOpen(true)
              }}
              onRollback={() => {
                setRollbackOpen(true)
              }}
              onCancel={() => {
                setCancelOpen(true)
              }}
              onNoShow={() => {
                setNoShowOpen(true)
              }}
              onModify={() => {
                void navigate(`/reservaciones/${String(detail.id)}/editar`)
              }}
              onReschedule={() => {
                void navigate(`/reservaciones/${String(detail.id)}/reprogramar`)
              }}
            />
            <Tabs
              label="Secciones de la reservación"
              tabs={[
                { id: 'rooms', label: 'Habitaciones', content: <RoomsTab reservation={detail} /> },
                {
                  id: 'account',
                  label: 'Estado de cuenta',
                  content: <AccountTab reservation={detail} timeZone={detail.hotel_timezone} />,
                },
                {
                  id: 'history',
                  label: 'Historial de estados',
                  content: (
                    <StatusHistoryTab
                      reservationId={detail.id}
                      timeZone={detail.hotel_timezone}
                    />
                  ),
                },
                {
                  id: 'emails',
                  label: 'Correos enviados',
                  content: <SentEmailsTab reservationId={detail.id} />,
                },
              ]}
            />
            {canRegisterPayment && (
              <PaymentDialog
                open={paymentOpen}
                onOpenChange={onPaymentOpenChange}
                reservation={{ id: detail.id, folio: detail.folio }}
                initialConcept={detail.status === 'pending_deposit' ? 'deposit' : 'balance'}
                suggestedAmount={
                  detail.status === 'pending_deposit'
                    ? pendingDeposit(detail)
                    : detail.account.balance_due
                }
                balanceDue={detail.account.balance_due}
                depositToConfirm={
                  detail.status === 'pending_deposit' ? detail.account.deposit_required : undefined
                }
              />
            )}
            {detail.allowed_actions.includes('add_charge') && (
              <AddChargeDialog
                open={addChargeOpen}
                onOpenChange={setAddChargeOpen}
                reservation={detail}
              />
            )}
            {detail.allowed_actions.includes('cancel') && (
              <CancelReservationDialog
                open={cancelOpen}
                onOpenChange={setCancelOpen}
                reservation={detail}
                onReschedule={
                  // Rescheduling only applies to a confirmed reservation (HU-17).
                  detail.status === 'confirmed' && detail.allowed_actions.includes('reschedule')
                    ? () => {
                        void navigate(`/reservaciones/${String(detail.id)}/reprogramar`)
                      }
                    : undefined
                }
              />
            )}
            {detail.allowed_actions.includes('mark_no_show') && (
              <MarkNoShowDialog open={noShowOpen} onOpenChange={setNoShowOpen} reservation={detail} />
            )}
            {detail.allowed_actions.includes('rollback_status') && detail.rollback_target && (
              <RollbackStatusDialog
                open={rollbackOpen}
                onOpenChange={setRollbackOpen}
                reservation={{ id: detail.id, folio: detail.folio, status: detail.status }}
                target={detail.rollback_target}
              />
            )}
          </>
        )}
      </PageState>
    </>
  )
}

function BackLink() {
  return (
    <Link to={LIST_PATH} className={styles.back}>
      <ArrowLeft size={18} aria-hidden="true" />
      Reservaciones
    </Link>
  )
}

interface ReservationHeaderProps {
  reservation: ReservationDetail
  onRegisterPayment: () => void
  onCheckIn: () => void
  onCheckOut: () => void
  onAddCharge: () => void
  onRollback: () => void
  onCancel: () => void
  onNoShow: () => void
  onModify: () => void
  onReschedule: () => void
}

function ReservationHeader({
  reservation,
  onRegisterPayment,
  onCheckIn,
  onCheckOut,
  onAddCharge,
  onRollback,
  onCancel,
  onNoShow,
  onModify,
  onReschedule,
}: ReservationHeaderProps) {
  const can = (action: ReservationDetail['allowed_actions'][number]) =>
    reservation.allowed_actions.includes(action)
  const source = reservation.source ? SOURCE_LABELS[reservation.source] : null

  return (
    <header className={styles.header}>
      <div className={styles.titles}>
        <h1 className={styles.title}>
          Reservación <span className={styles.folio}>{reservation.folio}</span>
        </h1>
        <StatusBadge kind="reservation" status={reservation.status} />
      </div>
      <dl className={styles.facts}>
        <div>
          <dt>Huésped</dt>
          <dd>
            <Link to={`/huespedes/${String(reservation.guest_id)}`} className={styles.guestLink}>
              {reservation.guest_name}
            </Link>
          </dd>
        </div>
        <div>
          <dt>Origen</dt>
          <dd>{source ?? '—'}</dd>
        </div>
        <div>
          <dt>Saldo</dt>
          <dd>{formatMxn(reservation.account.balance_due)}</dd>
        </div>
        {reservation.cancelled_at !== null && (
          <div>
            <dt>Cancelada</dt>
            <dd>
              {formatDateTime(reservation.cancelled_at, reservation.hotel_timezone)}
              {reservation.cancellation_type === 'hold_expired' && ' · venció el apartado'}
              {reservation.cancellation_type === 'guest_request' && ' · a petición del huésped'}
            </dd>
          </div>
        )}
      </dl>
      {reservation.status === 'pending_deposit' && reservation.hold_expires_at !== null && (
        <HoldCountdown expiresAt={reservation.hold_expires_at} timeZone={reservation.hotel_timezone} />
      )}
      <div className={styles.actions}>
        {can('register_payment') && (
          <Button icon={HandCoins} onClick={onRegisterPayment}>
            Registrar pago
          </Button>
        )}
        {can('check_in') && (
          <Button icon={LogIn} onClick={onCheckIn}>
            Hacer check-in
          </Button>
        )}
        {can('check_out') && (
          <Button icon={LogOut} onClick={onCheckOut}>
            Check-out
          </Button>
        )}
        {can('add_charge') && (
          <Button variant="secondary" icon={Plus} onClick={onAddCharge}>
            Agregar cargo
          </Button>
        )}
        {can('modify') && (
          <Button variant="secondary" icon={Pencil} onClick={onModify}>
            Modificar
          </Button>
        )}
        {can('reschedule') && (
          <Button variant="secondary" icon={CalendarClock} onClick={onReschedule}>
            Reprogramar
          </Button>
        )}
        {can('rollback_status') && reservation.rollback_target && (
          <Button variant="secondary" icon={Undo2} onClick={onRollback}>
            Regresar estado
          </Button>
        )}
        {can('mark_no_show') && (
          <Button variant="secondary" icon={UserX} onClick={onNoShow}>
            Marcar No-show
          </Button>
        )}
        {can('cancel') && (
          <Button variant="danger" icon={Ban} onClick={onCancel}>
            Cancelar reservación
          </Button>
        )}
      </div>
    </header>
  )
}

/** Live countdown to the end of the hold, with the exact moment in the time zone of the hotel. */
function HoldCountdown({ expiresAt, timeZone }: { expiresAt: string; timeZone: string }) {
  const now = useNow()
  const left = formatTimeLeft(expiresAt, now)
  return (
    <p className={left === null ? styles.holdExpired : styles.hold}>
      <Clock size={18} aria-hidden="true" />
      <span>
        {left === null ? (
          EXPIRED_LABEL
        ) : (
          <>
            El apartado vence en <strong>{left}</strong>
          </>
        )}
        {` · ${formatDateTime(expiresAt, timeZone)}`}
      </span>
    </p>
  )
}
