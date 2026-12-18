import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CircleAlert, HandCoins, LogIn, TriangleAlert } from 'lucide-react'
import { useState } from 'react'
import { useNavigate, useParams } from 'react-router'

import { ApiError, isConnectionError } from '../../shared/api'
import {
  Button,
  EmptyState,
  FormField,
  PageHeader,
  PageState,
  Select,
  TextField,
} from '../../shared/design-system'
import { formatCalendarDate, formatMxn } from '../../shared/format'
import { useDebouncedValue } from '../../shared/hooks/use-debounced-value'
import { Notice } from '../../shared/standalone'
import { availabilityQueryKeys } from '../availability/availability-api'
import { PaymentDialog } from '../payments/PaymentDialog'
import { BackLink } from './BackLink'
import {
  checkInQueryKeys,
  checkInReservation,
  ID_DOCUMENT_TYPE_LABELS,
  isBalanceDue,
  isRoomOutOfService,
  quoteCheckIn,
  type CheckInQuote,
  type IdDocumentType,
  type RoomGuestsInput,
} from './check-in-api'
import { fromHotelLocalInput, toHotelLocalInput } from './check-in-time'
import { LeaveDialog } from './LeaveDialog'
import type { ReservationCheckedInState } from './reservation-modified-state'
import { detailPath } from './reservation-paths'
import {
  fetchReservation,
  reservationQueryKeys,
  type ReservationDetail,
  type ReservationRoom,
} from './reservations-api'
import { useLeaveGuard } from './use-leave-guard'
import styles from './CheckInPage.module.css'

export const CHECK_IN_LEAVE_TITLE = '¿Salir sin hacer el check-in?'
export const CHECK_IN_LEAVE_DESCRIPTION =
  'Perderás la identificación y las personas que capturaste.'

const QUOTE_DEBOUNCE_MS = 400
const ID_NUMBER_REQUIRED_MESSAGE = 'Captura el número de identificación'
const ARRIVAL_REQUIRED_MESSAGE = 'Captura la hora de llegada'
const GENERIC_FAILURE_MESSAGE = 'No se pudo hacer el check-in. Inténtalo de nuevo en unos momentos.'
const ID_TYPE_OPTIONS = (Object.keys(ID_DOCUMENT_TYPE_LABELS) as IdDocumentType[]).map((type) => ({
  value: type,
  label: ID_DOCUMENT_TYPE_LABELS[type],
}))

function retryUnlessRefused(failures: number, error: unknown): boolean {
  return !(error instanceof ApiError && error.status < 500) && failures < 2
}

function activeRooms(reservation: ReservationDetail): ReservationRoom[] {
  return reservation.rooms.filter((room) => room.released_at === null)
}

/** The people of every room as integers, or null while any field is empty or not a number of at least 1. */
function parsedGuests(
  rooms: readonly ReservationRoom[],
  typed: Record<number, string>,
): RoomGuestsInput[] | null {
  const parsed: RoomGuestsInput[] = []
  for (const room of rooms) {
    const text = (typed[room.id] ?? '').trim()
    if (!/^\d+$/.test(text) || Number(text) < 1) return null
    parsed.push({ reservation_room_id: room.id, guests: Number(text) })
  }
  return parsed
}

/** Why the check-in is not offered, in words (the API only lists the action when the status and the day allow it). */
function unavailableReason(reservation: ReservationDetail): string {
  if (reservation.status !== 'confirmed') {
    return 'Solo las reservaciones confirmadas pueden hacer el check-in.'
  }
  const firstDay = activeRooms(reservation)
    .map((room) => room.check_in_date)
    .sort()[0]
  return firstDay
    ? `El check-in estará disponible desde el día de entrada: ${formatCalendarDate(firstDay)}.`
    : 'La reservación no tiene habitaciones activas.'
}

/**
 * `/reservaciones/:id/check-in` (HU-18, RF-24 to RF-26): identification, people per room and the real
 * arrival of the guest, the extra person charge quoted live, the balance with **Cobrar**, and
 * **Completar check-in**, enabled only when nothing is left to pay.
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
        (detail.allowed_actions.includes('check_in') ? (
          <CheckIn reservation={detail} />
        ) : (
          <>
            <BackLink to={detailPath(detail.id)} label={`Reservación ${detail.folio}`} />
            <EmptyState
              title="Esta reservación no puede hacer el check-in"
              description={unavailableReason(detail)}
            />
          </>
        ))}
    </PageState>
  )
}

function CheckIn({ reservation }: { reservation: ReservationDetail }) {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const rooms = activeRooms(reservation)
  const timeZone = reservation.hotel_timezone

  const [idType, setIdType] = useState<IdDocumentType>('ine')
  const [idNumber, setIdNumber] = useState('')
  const [typedGuests, setTypedGuests] = useState<Record<number, string>>(() =>
    Object.fromEntries(rooms.map((room) => [room.id, String(room.guests_count)])),
  )
  const [initialGuests] = useState(() => JSON.stringify(typedGuests))
  const [arrival, setArrival] = useState(() => toHotelLocalInput(new Date(), timeZone))
  const [arrivalEdited, setArrivalEdited] = useState(false)
  const [attempted, setAttempted] = useState(false)
  const [paymentOpen, setPaymentOpen] = useState(false)

  const guests = parsedGuests(rooms, typedGuests)
  const guestsKey = JSON.stringify(guests)
  const settledGuestsKey = useDebouncedValue(guestsKey, QUOTE_DEBOUNCE_MS)
  const settledGuests = settledGuestsKey === guestsKey ? guests : null

  const hasChanges =
    idNumber !== '' || JSON.stringify(typedGuests) !== initialGuests || arrivalEdited
  const { blocker, allowLeaving } = useLeaveGuard(hasChanges)

  const quote = useQuery({
    queryKey: checkInQueryKeys.quote(reservation.id, settledGuests ?? []),
    queryFn: () => quoteCheckIn(reservation.id, settledGuests ?? []),
    enabled: settledGuests !== null,
    placeholderData: keepPreviousData,
    retry: retryUnlessRefused,
    // The account moves with every payment: never reuse an old answer.
    staleTime: 0,
  })
  const quoted = quote.data
  const isQuoting = guests !== null && (settledGuests === null || quote.isFetching)

  const completing = useMutation({
    mutationFn: () => {
      const arrivedAt = arrivalEdited ? fromHotelLocalInput(arrival, timeZone) : null
      return checkInReservation(reservation.id, {
        id_document_type: idType,
        id_document_number: idNumber.trim(),
        rooms: guests ?? [],
        ...(arrivedAt ? { arrived_at: arrivedAt } : {}),
      })
    },
    onSuccess: (checkedIn) => {
      void queryClient.invalidateQueries({
        queryKey: reservationQueryKeys.all,
      })
      void queryClient.invalidateQueries({
        queryKey: availabilityQueryKeys.all,
      })
      allowLeaving()
      const state: ReservationCheckedInState = {
        reservationCheckedIn: {
          additionalCharge: checkedIn.additional_charge_total,
        },
      }
      void navigate(detailPath(reservation.id), { state })
    },
    onError: (error) => {
      // The account moved (a payment, another change): show the balance as it is now.
      if (isBalanceDue(error) || isRoomOutOfService(error)) void quote.refetch()
    },
  })

  const failure = completing.error
  const fieldError = (field: string) =>
    failure instanceof ApiError && failure.status === 422 ? failure.fieldMessage(field) : undefined
  const idNumberError =
    attempted && idNumber.trim() === ''
      ? ID_NUMBER_REQUIRED_MESSAGE
      : fieldError('id_document_number')
  const arrivalError =
    attempted && arrivalEdited && fromHotelLocalInput(arrival, timeZone) === null
      ? ARRIVAL_REQUIRED_MESSAGE
      : fieldError('arrived_at')
  const guestsError = fieldError('guests') ?? fieldError('rooms')
  const quoteError =
    quote.error instanceof ApiError && quote.error.status < 500
      ? quote.error.message
      : quote.isError
        ? 'No se pudo calcular el saldo. Inténtalo de nuevo en unos momentos.'
        : null
  const submitError =
    failure === null || (failure instanceof ApiError && failure.status === 422)
      ? null
      : isConnectionError(failure)
        ? 'No hay conexión con el servidor. Revisa tu red e inténtalo de nuevo.'
        : failure instanceof ApiError && failure.status === 409
          ? failure.message
          : GENERIC_FAILURE_MESSAGE

  const balanceDue = quoted ? Number(quoted.balance_due) : null
  const blockingMessage = quoted?.blocking_message ?? null
  const canComplete =
    quoted !== undefined &&
    balanceDue !== null &&
    balanceDue <= 0 &&
    !isQuoting &&
    blockingMessage === null
  const payableRooms = guests

  function complete() {
    setAttempted(true)
    if (idNumber.trim() === '' || guests === null) return
    if (arrivalEdited && fromHotelLocalInput(arrival, timeZone) === null) return
    completing.mutate()
  }

  function changeGuests(roomId: number, value: string) {
    completing.reset()
    setTypedGuests((current) => ({ ...current, [roomId]: value }))
  }

  return (
    <>
      <BackLink to={detailPath(reservation.id)} label={`Reservación ${reservation.folio}`} />
      <PageHeader
        title={`Check-in de la reservación ${reservation.folio}`}
        description={`Huésped: ${reservation.guest_name}. Registra su identificación, cuántas personas llegan y cobra el saldo para completar el check-in.`}
      />
      <form
        className={styles.layout}
        noValidate
        onSubmit={(event) => {
          event.preventDefault()
          complete()
        }}
      >
        <fieldset className={styles.section}>
          <legend className={styles.sectionTitle}>Identificación</legend>
          <div className={styles.fields}>
            <FormField label="Tipo de identificación" required>
              <Select
                options={ID_TYPE_OPTIONS}
                value={idType}
                onChange={(event) => {
                  completing.reset()
                  setIdType(event.target.value as IdDocumentType)
                }}
              />
            </FormField>
            <FormField label="Número de identificación" required error={idNumberError}>
              <TextField
                value={idNumber}
                maxLength={40}
                autoComplete="off"
                onChange={(event) => {
                  completing.reset()
                  setIdNumber(event.target.value)
                }}
              />
            </FormField>
          </div>
        </fieldset>

        <fieldset className={styles.section}>
          <legend className={styles.sectionTitle}>Personas y llegada</legend>
          <div className={styles.fields}>
            {rooms.map((room) => {
              const quotedRoom = quoted?.rooms.find(
                (candidate) => candidate.reservation_room_id === room.id,
              )
              return (
                <FormField
                  key={room.id}
                  label={`Personas en la habitación ${room.room_code}`}
                  required
                  help={
                    quotedRoom
                      ? `Incluye ${String(quotedRoom.included_capacity)}, máximo ${String(quotedRoom.max_capacity)}.`
                      : undefined
                  }
                  error={rooms.length === 1 ? guestsError : undefined}
                >
                  <TextField
                    type="number"
                    inputMode="numeric"
                    min={1}
                    max={quotedRoom?.max_capacity}
                    value={typedGuests[room.id] ?? ''}
                    onChange={(event) => {
                      changeGuests(room.id, event.target.value)
                    }}
                  />
                </FormField>
              )
            })}
            <FormField
              label="Hora real de llegada"
              help="De forma predeterminada es la hora actual; no puede ser futura."
              error={arrivalError}
            >
              <TextField
                type="datetime-local"
                value={arrival}
                max={toHotelLocalInput(new Date(), timeZone)}
                onChange={(event) => {
                  completing.reset()
                  setArrivalEdited(true)
                  setArrival(event.target.value)
                }}
              />
            </FormField>
          </div>
          {rooms.length > 1 && guestsError && (
            <Notice icon={CircleAlert} role="alert" tone="danger">
              {guestsError}
            </Notice>
          )}
        </fieldset>

        {blockingMessage && (
          <Notice
            icon={CircleAlert}
            role="alert"
            tone="danger"
            title="Hay una habitación fuera de servicio"
          >
            {`${blockingMessage}. Cambia la habitación de la reservación o ponla en servicio para continuar.`}
          </Notice>
        )}

        <section className={styles.section} aria-labelledby="check-in-balance">
          <h2 id="check-in-balance" className={styles.sectionTitle}>
            Saldo
          </h2>
          {quoteError && (
            <Notice icon={CircleAlert} role="alert" tone="danger">
              {quoteError}
            </Notice>
          )}
          {quoted && !quoteError && (
            <BalanceBlock
              quote={quoted}
              isUpdating={isQuoting}
              onCollect={() => {
                setPaymentOpen(true)
              }}
            />
          )}
          {!quoted && !quoteError && (
            <p className={styles.settled} role="status">
              Calculando el saldo…
            </p>
          )}
        </section>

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
            disabled={completing.isPending}
            onClick={() => void navigate(detailPath(reservation.id))}
          >
            Cancelar
          </Button>
          <Button
            type="submit"
            icon={LogIn}
            loading={completing.isPending}
            disabled={!canComplete || quoteError !== null}
          >
            Completar check-in
          </Button>
        </div>
      </form>

      {quoted && payableRooms && (
        <PaymentDialog
          open={paymentOpen}
          onOpenChange={setPaymentOpen}
          reservation={{ id: reservation.id, folio: reservation.folio }}
          initialConcept="balance"
          suggestedAmount={quoted.balance_due}
          balanceDue={quoted.balance_due}
          checkInGuests={payableRooms}
        />
      )}
      <LeaveDialog
        blocker={blocker}
        title={CHECK_IN_LEAVE_TITLE}
        description={CHECK_IN_LEAVE_DESCRIPTION}
      >
        Si sales ahora, el check-in no se registra y tendrás que capturar los datos otra vez.
      </LeaveDialog>
    </>
  )
}

function BalanceBlock({
  quote,
  isUpdating,
  onCollect,
}: {
  quote: CheckInQuote
  isUpdating: boolean
  onCollect: () => void
}) {
  const owes = Number(quote.balance_due) > 0
  const extraRooms = quote.rooms.filter((room) => room.additional_persons > 0)
  return (
    <div className={styles.balance} aria-busy={isUpdating}>
      <dl className={styles.figures} aria-live="polite">
        <div>
          <dt>Total</dt>
          <dd>{formatMxn(quote.total)}</dd>
        </div>
        <div>
          <dt>Anticipo pagado</dt>
          <dd>{formatMxn(quote.paid_total)}</dd>
        </div>
        <div>
          <dt>Por cobrar</dt>
          <dd>{formatMxn(quote.balance_due)}</dd>
        </div>
      </dl>
      {extraRooms.length > 0 && (
        <ul className={styles.extraCharges} aria-label="Cargo por persona extra">
          {extraRooms.map((room) => (
            <li key={room.reservation_room_id}>
              {`Persona extra en la habitación ${room.room_code}: ${String(room.additional_persons)} × ${String(room.nights)} ${room.nights === 1 ? 'noche' : 'noches'} × ${formatMxn(room.extra_person_price)} = `}
              <strong>{formatMxn(room.additional_amount)}</strong>
            </li>
          ))}
        </ul>
      )}
      <div className={styles.balanceActions}>
        <Button icon={HandCoins} disabled={!owes || isUpdating} onClick={onCollect}>
          Cobrar
        </Button>
        {!owes && (
          <p className={styles.settled}>El saldo está cubierto: ya puedes completar el check-in.</p>
        )}
      </div>
    </div>
  )
}
