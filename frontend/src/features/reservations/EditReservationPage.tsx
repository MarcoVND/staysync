import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, TriangleAlert } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'

import { ApiError, isConnectionError } from '../../shared/api'
import { Button, EmptyState, PageHeader, PageState } from '../../shared/design-system'
import { Notice } from '../../shared/standalone'
import { availabilityQueryKeys } from '../availability/availability-api'
import { StayChangeComparison } from './StayChangeComparison'
import { LeaveDialog } from './LeaveDialog'
import { useLeaveGuard } from './use-leave-guard'
import type { ReservationModifiedState } from './reservation-modified-state'
import { StayStep } from './StayStep'
import { RoomQuote } from './SummaryStep'
import {
  draftFromReservation,
  draftSnapshot,
  stayOf,
  stayRequestOf,
  type ReservationDraft,
} from './reservation-draft'
import {
  fetchReservation,
  isRoomNotAvailable,
  modifyReservation,
  quoteStayChange,
  reservationQueryKeys,
  RESERVATION_NOT_MODIFIABLE_CODE,
  TOTAL_BELOW_PAID_CODE,
  type ReservationDetail,
  type StayChangeQuote,
  type StayRequest,
} from './reservations-api'
import styles from './NewReservationPage.module.css'

export const EDIT_LEAVE_TITLE = '¿Salir sin guardar los cambios?'
export const EDIT_LEAVE_DESCRIPTION = 'Perderás los cambios que hiciste a la reservación.'
export const GUEST_WITHOUT_EMAIL_MESSAGE =
  'El huésped no tiene correo: no se le avisará del cambio. Avísale por otro medio.'
const QUOTE_FAILED_MESSAGE = 'No se pudo calcular el cambio. Inténtalo de nuevo en unos momentos.'
const SAVE_FAILED_MESSAGE = 'No se pudo guardar el cambio. Inténtalo de nuevo en unos momentos.'

function detailPath(reservationId: number): string {
  return `/reservaciones/${String(reservationId)}`
}

/** The message of a refusal the API explains (422 and 409 with a code), or the generic one. */
function failureMessage(error: unknown, fallback: string): string {
  if (isConnectionError(error))
    return 'No hay conexión con el servidor. Revisa tu red e inténtalo de nuevo.'
  if (
    error instanceof ApiError &&
    (error.status === 422 || error.code === RESERVATION_NOT_MODIFIABLE_CODE)
  ) {
    return error.message
  }
  return fallback
}

/**
 * `/reservaciones/:id/editar` (HU-15): the same form as step 1 of the wizard, filled in with the
 * current stay. «Cotizar cambio» compares the new stay with the current one; «Aplicar cambio» saves it.
 */
export function Component() {
  const reservationId = Number(useParams().id)
  const isValidId = Number.isInteger(reservationId) && reservationId > 0

  const reservation = useQuery({
    queryKey: reservationQueryKeys.detail(reservationId),
    queryFn: () => fetchReservation(reservationId),
    enabled: isValidId,
    retry: (failures, error) => !(error instanceof ApiError && error.status < 500) && failures < 2,
  })
  const detail = reservation.data

  const notFound =
    !isValidId || (reservation.error instanceof ApiError && reservation.error.status === 404)
  if (notFound) {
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
        (detail.allowed_actions.includes('modify') ? (
          <EditForm reservation={detail} />
        ) : (
          <>
            <BackLink to={detailPath(detail.id)} label={`Reservación ${detail.folio}`} />
            <EmptyState
              title="Esta reservación ya no se puede modificar"
              description="Solo se pueden modificar las reservaciones pendientes de anticipo o confirmadas."
            />
          </>
        ))}
    </PageState>
  )
}

function BackLink({ to, label }: { to: string; label: string }) {
  return (
    <Link to={to} className={styles.back}>
      <ArrowLeft size={18} aria-hidden="true" />
      {label}
    </Link>
  )
}

function EditForm({ reservation }: { reservation: ReservationDetail }) {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [draft, setDraft] = useState<ReservationDraft>(() => draftFromReservation(reservation))
  const [initialSnapshot] = useState(() => draftSnapshot(draft))
  const [quote, setQuote] = useState<StayChangeQuote | null>(null)
  const [conflictMessage, setConflictMessage] = useState<string | null>(null)

  const hasChanges = draftSnapshot(draft) !== initialSnapshot
  const { blocker, allowLeaving } = useLeaveGuard(hasChanges)
  const stay = stayOf(draft)

  /** A room was taken first: the capture stays and the free rooms are asked again. */
  function warnAboutConflict(message: string) {
    setQuote(null)
    setConflictMessage(message)
    void queryClient.invalidateQueries({ queryKey: availabilityQueryKeys.all })
  }

  const quoting = useMutation({
    mutationFn: (request: StayRequest) => quoteStayChange(reservation.id, request),
    onSuccess: setQuote,
    onError: (error) => {
      if (isRoomNotAvailable(error)) warnAboutConflict(error.message)
    },
  })

  const saving = useMutation({
    mutationFn: (request: StayRequest) => modifyReservation(reservation.id, request),
    onSuccess: (modified) => {
      void queryClient.invalidateQueries({
        queryKey: reservationQueryKeys.all,
      })
      void queryClient.invalidateQueries({
        queryKey: availabilityQueryKeys.all,
      })
      allowLeaving()
      const state: ReservationModifiedState = {
        reservationModified: { guestNotified: modified.guest_notified },
      }
      void navigate(detailPath(reservation.id), { state })
    },
    onError: (error) => {
      if (isRoomNotAvailable(error)) warnAboutConflict(error.message)
    },
  })

  function change(changes: Partial<ReservationDraft>) {
    // What was compared is no longer what is on the form.
    setQuote(null)
    quoting.reset()
    saving.reset()
    setDraft((current) => ({ ...current, ...changes }))
  }

  function compare() {
    if (!stay) return
    setConflictMessage(null)
    quoting.mutate(stayRequestOf(draft, stay))
  }

  function apply() {
    if (!stay) return
    saving.mutate(stayRequestOf(draft, stay))
  }

  const quoteError =
    quoting.isError && !isRoomNotAvailable(quoting.error)
      ? failureMessage(quoting.error, QUOTE_FAILED_MESSAGE)
      : null
  const saveError =
    saving.isError && !isRoomNotAvailable(saving.error)
      ? failureMessage(saving.error, SAVE_FAILED_MESSAGE)
      : null
  const errorMessage = saveError ?? quoteError
  const belowPaid =
    (quoting.error instanceof ApiError && quoting.error.code === TOTAL_BELOW_PAID_CODE) ||
    (saving.error instanceof ApiError && saving.error.code === TOTAL_BELOW_PAID_CODE)

  return (
    <>
      <BackLink to={detailPath(reservation.id)} label={`Reservación ${reservation.folio}`} />
      <PageHeader
        title={`Modificar la reservación ${reservation.folio}`}
        description="Cambia las fechas, las habitaciones o las personas. Los pagos registrados se conservan."
      />
      <div className={styles.stepBody}>
        {reservation.guest_email === null && (
          <Notice icon={TriangleAlert} role="status">
            {GUEST_WITHOUT_EMAIL_MESSAGE}
          </Notice>
        )}
        <StayStep
          draft={draft}
          onChange={change}
          conflictMessage={conflictMessage}
          onNext={compare}
          excludeReservationId={reservation.id}
          continueLabel="Cotizar cambio"
          isContinuing={quoting.isPending}
        />
        {errorMessage && (
          <Notice
            icon={TriangleAlert}
            role="alert"
            tone="danger"
            title={belowPaid ? 'El nuevo total es menor a lo pagado' : undefined}
          >
            {errorMessage}
          </Notice>
        )}
        {quote && (
          <>
            <StayChangeComparison quote={quote} />
            {quote.rooms.map((room) => (
              <RoomQuote key={room.room_id} room={room} />
            ))}
            <div className={styles.footer}>
              <Button
                variant="secondary"
                disabled={saving.isPending}
                onClick={() => void navigate(detailPath(reservation.id))}
              >
                Cancelar
              </Button>
              <Button loading={saving.isPending} onClick={apply}>
                Aplicar cambio
              </Button>
            </div>
          </>
        )}
      </div>
      <LeaveDialog blocker={blocker} title={EDIT_LEAVE_TITLE} description={EDIT_LEAVE_DESCRIPTION}>
        Si sales ahora, los cambios no se guardarán.
      </LeaveDialog>
    </>
  )
}
