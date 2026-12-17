import { useQuery } from '@tanstack/react-query'
import { CalendarClock, CircleX } from 'lucide-react'
import { useNavigate, useParams } from 'react-router'

import { ApiError } from '../../shared/api'
import { EmptyState, PageHeader, PageState } from '../../shared/design-system'
import { formatCalendarDate } from '../../shared/format'
import { Notice } from '../../shared/standalone'
import { BackLink } from './BackLink'
import { detailPath } from './reservation-paths'
import type { ReservationRescheduledState } from './reservation-modified-state'
import { StayChangeForm } from './StayChangeForm'
import type { StayDateLimits } from './StayStep'
import {
  fetchReschedulingWindow,
  fetchReservation,
  quoteReschedule,
  rescheduleReservation,
  reservationQueryKeys,
  type ReschedulingWindow,
  type ReservationDetail,
} from './reservations-api'

export const RESCHEDULE_LEAVE_TITLE = '¿Salir sin reprogramar?'
export const RESCHEDULE_LEAVE_DESCRIPTION = 'Perderás las fechas y habitaciones que elegiste.'

function retryUnlessRefused(failures: number, error: unknown): boolean {
  return !(error instanceof ApiError && error.status < 500) && failures < 2
}

/** What limits the dates, in words: every night must be on or before the deadline of the validity. */
function limitsOf(window: ReschedulingWindow): StayDateLimits {
  return {
    earliestCheckIn: window.earliest_check_in,
    latestCheckOut: window.latest_check_out,
    explanation:
      `La vigencia del anticipo termina el ${formatCalendarDate(window.deadline)}: ` +
      `la última noche puede ser esa y la salida, a más tardar el ${formatCalendarDate(window.latest_check_out)}.`,
  }
}

/**
 * `/reservaciones/:id/reprogramar` (HU-17, RF-22): moves a confirmed reservation to other dates
 * (and rooms) keeping the guest and the deposit already paid. It shows the deadline of the validity,
 * the calendar only offers dates inside it, and once it has passed the screen blocks with a message
 * and no form. It reuses the form of HU-15.
 */
export function Component() {
  const reservationId = Number(useParams().id)
  const isValidId = Number.isInteger(reservationId) && reservationId > 0

  const reservation = useQuery({
    queryKey: reservationQueryKeys.detail(reservationId),
    queryFn: () => fetchReservation(reservationId),
    enabled: isValidId,
    retry: retryUnlessRefused,
  })
  const detail = reservation.data
  const canReschedule = detail?.allowed_actions.includes('reschedule') ?? false

  const validity = useQuery({
    queryKey: reservationQueryKeys.validity(reservationId),
    queryFn: () => fetchReschedulingWindow(reservationId),
    enabled: isValidId && canReschedule,
    retry: retryUnlessRefused,
    // The validity depends on today: never reuse an old answer.
    staleTime: 0,
  })

  const notFound =
    !isValidId ||
    (reservation.error instanceof ApiError && reservation.error.status === 404) ||
    (validity.error instanceof ApiError && validity.error.status === 404)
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

  const refusedByStatus = validity.error instanceof ApiError && validity.error.status === 409
  const blockedByStatus = (detail !== undefined && !canReschedule) || refusedByStatus

  return (
    <PageState
      isLoading={reservation.isPending || (canReschedule && validity.isPending)}
      isError={reservation.isError || (validity.isError && !refusedByStatus)}
      onRetry={() => {
        void reservation.refetch()
        if (canReschedule) void validity.refetch()
      }}
      errorMessage="No pudimos cargar la reservación. Inténtalo de nuevo."
    >
      {detail &&
        (blockedByStatus ? (
          <>
            <BackLink to={detailPath(detail.id)} label={`Reservación ${detail.folio}`} />
            <EmptyState
              title="Esta reservación no se puede reprogramar"
              description="Solo se pueden reprogramar las reservaciones confirmadas."
            />
          </>
        ) : (
          validity.data && <Reschedule reservation={detail} window={validity.data} />
        ))}
    </PageState>
  )
}

function Reschedule({
  reservation,
  window,
}: {
  reservation: ReservationDetail
  window: ReschedulingWindow
}) {
  const navigate = useNavigate()
  const deadline = formatCalendarDate(window.deadline)

  if (!window.is_within_validity) {
    return (
      <>
        <BackLink to={detailPath(reservation.id)} label={`Reservación ${reservation.folio}`} />
        <PageHeader title={`Reprogramar la reservación ${reservation.folio}`} />
        <Notice icon={CircleX} role="alert" tone="danger" title="La vigencia del anticipo terminó">
          {`La vigencia terminó el ${deadline}: ya no se puede reprogramar esta reservación. Puedes modificarla o cancelarla desde su detalle.`}
        </Notice>
      </>
    )
  }

  return (
    <>
      <BackLink to={detailPath(reservation.id)} label={`Reservación ${reservation.folio}`} />
      <PageHeader
        title={`Reprogramar la reservación ${reservation.folio}`}
        description="Elige nuevas fechas: el anticipo pagado se traslada y el total se recalcula con las tarifas de esas fechas."
      />
      <StayChangeForm
        reservation={reservation}
        kind="reschedule"
        quote={(request) => quoteReschedule(reservation.id, request)}
        apply={(request) => rescheduleReservation(reservation.id, request)}
        onApplied={(rescheduled) => {
          const state: ReservationRescheduledState = {
            reservationRescheduled: {
              guestNotified: rescheduled.guest_notified,
            },
          }
          void navigate(detailPath(reservation.id), { state })
        }}
        leaveTitle={RESCHEDULE_LEAVE_TITLE}
        leaveDescription={RESCHEDULE_LEAVE_DESCRIPTION}
        dateLimits={limitsOf(window)}
        quoteLabel="Cotizar reprogramación"
        applyLabel="Reprogramar"
        intro={
          <Notice icon={CalendarClock} role="status" title={`Fecha límite: ${deadline}`}>
            {`Puedes reprogramar hasta el ${deadline}, la vigencia del anticipo desde que se confirmó la reservación. Las noches de la nueva estancia deben quedar dentro de esa fecha (la salida puede ser el día siguiente).`}
          </Notice>
        }
      />
    </>
  )
}
