import { useQuery } from '@tanstack/react-query'
import { useNavigate, useParams } from 'react-router'

import { ApiError } from '../../shared/api'
import { EmptyState, PageHeader, PageState } from '../../shared/design-system'
import type { ReservationModifiedState } from './reservation-modified-state'
import { BackLink } from './BackLink'
import { detailPath } from './reservation-paths'
import { StayChangeForm } from './StayChangeForm'
import {
  fetchReservation,
  modifyReservation,
  quoteStayChange,
  reservationQueryKeys,
  type ReservationDetail,
} from './reservations-api'

export const EDIT_LEAVE_TITLE = '¿Salir sin guardar los cambios?'
export const EDIT_LEAVE_DESCRIPTION = 'Perderás los cambios que hiciste a la reservación.'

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

function EditForm({ reservation }: { reservation: ReservationDetail }) {
  const navigate = useNavigate()
  return (
    <>
      <BackLink to={detailPath(reservation.id)} label={`Reservación ${reservation.folio}`} />
      <PageHeader
        title={`Modificar la reservación ${reservation.folio}`}
        description="Cambia las fechas, las habitaciones o las personas. Los pagos registrados se conservan."
      />
      <StayChangeForm
        reservation={reservation}
        kind="modify"
        quote={(request) => quoteStayChange(reservation.id, request)}
        apply={(request) => modifyReservation(reservation.id, request)}
        onApplied={(modified) => {
          const state: ReservationModifiedState = {
            reservationModified: { guestNotified: modified.guest_notified },
          }
          void navigate(detailPath(reservation.id), { state })
        }}
        leaveTitle={EDIT_LEAVE_TITLE}
        leaveDescription={EDIT_LEAVE_DESCRIPTION}
      />
    </>
  )
}
