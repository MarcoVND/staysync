import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, CalendarX, UserRoundX } from 'lucide-react'
import { Link, useParams } from 'react-router'

import { ApiError } from '../../shared/api'
import {
  Button,
  Card,
  CardHeader,
  EmptyState,
  PageHeader,
  PageState,
  StatusBadge,
  Table,
  useToast,
  type TableColumn,
} from '../../shared/design-system'
import { formatCalendarDate } from '../../shared/format'
import { GuestForm } from './GuestForm'
import { guestToFormValues, SERVER_GUEST_FIELDS } from './guest-form-schema'
import {
  fetchGuest,
  guestsQueryKeys,
  updateGuest,
  type GuestInput,
  type GuestReservation,
} from './guests-api'
import styles from './GuestDetailPage.module.css'

const FORM_ID = 'edit-guest-form'
const GUESTS_PATH = '/huespedes'

export const GUEST_UPDATED_MESSAGE = 'Datos del huésped guardados'

const HISTORY_COLUMNS: TableColumn<GuestReservation>[] = [
  {
    id: 'folio',
    header: 'Folio',
    cell: (reservation) => (
      <Link to={`/reservaciones/${String(reservation.reservation_id)}`} className={styles.link}>
        {reservation.folio}
      </Link>
    ),
  },
  {
    id: 'status',
    header: 'Estado',
    cell: (reservation) => <StatusBadge kind="reservation" status={reservation.status} />,
  },
  {
    id: 'stay',
    header: 'Estancia',
    cell: (reservation) =>
      `${formatCalendarDate(reservation.check_in)} – ${formatCalendarDate(reservation.check_out)}`,
  },
  { id: 'rooms', header: 'Habitaciones', cell: (reservation) => reservation.room_codes.join(', ') },
]

function isFieldError(error: unknown): boolean {
  return error instanceof ApiError && SERVER_GUEST_FIELDS.some((field) => error.fieldMessage(field))
}

/** `/huespedes/:id`: the data of a guest, to correct, and the history of their reservations. */
export function Component() {
  const params = useParams()
  const guestId = Number(params.id)
  const queryClient = useQueryClient()
  const { notify } = useToast()

  const guest = useQuery({
    queryKey: guestsQueryKeys.detail(guestId),
    queryFn: () => fetchGuest(guestId),
    enabled: Number.isInteger(guestId),
    // A 4xx answer will not change by asking again; a failed connection might.
    retry: (failures, error) => !(error instanceof ApiError && error.status < 500) && failures < 2,
  })

  const edition = useMutation({
    mutationFn: (input: GuestInput) => updateGuest(guestId, input),
    onSuccess: async () => {
      notify({ title: GUEST_UPDATED_MESSAGE, tone: 'success' })
      await queryClient.invalidateQueries({ queryKey: guestsQueryKeys.all })
    },
    onError: (error) => {
      if (isFieldError(error)) return
      notify({
        title: 'No se pudieron guardar los cambios',
        description: 'Revisa tu conexión e inténtalo de nuevo.',
        tone: 'danger',
      })
    },
  })

  const notFound = guest.error instanceof ApiError && guest.error.status === 404
  const detail = guest.data

  return (
    <>
      <Link to={GUESTS_PATH} className={styles.back}>
        <ArrowLeft size={16} aria-hidden="true" />
        Volver a huéspedes
      </Link>
      <PageState
        isLoading={guest.isLoading}
        isError={guest.isError && !notFound}
        onRetry={() => {
          void guest.refetch()
        }}
        isEmpty={notFound || !Number.isInteger(guestId)}
        empty={{
          icon: UserRoundX,
          title: 'No encontramos a este huésped',
          description: 'Puede que ya no exista. Regresa a la lista para elegir otro.',
        }}
      >
        {detail && (
          <>
            <PageHeader title={detail.full_name} description={`Teléfono ${detail.phone}`} />
            <div className={styles.sections}>
              <Card>
                <CardHeader title="Datos del huésped" />
                <div className={styles.form}>
                  <GuestForm
                    key={`${detail.full_name}|${detail.phone}|${detail.email ?? ''}|${detail.origin ?? ''}|${detail.notes ?? ''}`}
                    formId={FORM_ID}
                    initialValues={guestToFormValues(detail)}
                    onSubmit={(input) => {
                      edition.mutate(input)
                    }}
                    serverError={edition.error}
                  />
                </div>
                <div className={styles.actions}>
                  <Button type="submit" form={FORM_ID} loading={edition.isPending}>
                    Guardar cambios
                  </Button>
                </div>
              </Card>
              <Card>
                <CardHeader
                  title="Historial de reservaciones"
                  description="De la más reciente a la más antigua."
                />
                <Table
                  caption="Historial de reservaciones del huésped"
                  columns={HISTORY_COLUMNS}
                  rows={detail.reservations}
                  getRowId={(reservation) => reservation.reservation_id}
                  emptyState={
                    <EmptyState
                      icon={CalendarX}
                      title="Sin reservaciones"
                      description="Cuando este huésped tenga una reservación aparecerá aquí."
                    />
                  }
                />
              </Card>
            </div>
          </>
        )}
      </PageState>
    </>
  )
}
