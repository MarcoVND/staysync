import { useQuery } from '@tanstack/react-query'
import { BedDouble, TriangleAlert, Users, X } from 'lucide-react'

import { hotelSessionStore, useSession } from '../../shared/auth'
import {
  Button,
  FormField,
  PageState,
  DateRangePicker,
  TextField,
} from '../../shared/design-system'
import { Notice } from '../../shared/standalone'
import { AvailableRoomList } from '../availability/AvailableRoomList'
import {
  availabilityQueryKeys,
  fetchAvailability,
  MAX_AVAILABILITY_NIGHTS,
  type AvailableRoom,
} from '../availability/availability-api'
import { fromIsoDate, hotelToday } from '../availability/availability-dates'
import {
  capacityLevel,
  stayOf,
  type DraftRoom,
  type ReservationDraft,
} from './reservation-draft'
import { StepHeading } from './StepHeading'
import styles from './NewReservationPage.module.css'

const RANGE_HELP = `Hasta ${String(MAX_AVAILABILITY_NIGHTS)} noches.`
export const ROOM_TAKEN_MESSAGE = 'Ya no está libre para estas fechas. Quítala o cambia las fechas.'

/** The dates the calendar may offer (the validity of the deposit, HU-17), as `YYYY-MM-DD` days. */
export interface StayDateLimits {
  earliestCheckIn: string
  /** The latest day the guest may leave: the night before it is the last one allowed. */
  latestCheckOut: string
  /** Why those limits exist, shown under the calendar and in the error. */
  explanation: string
}

export interface StayStepProps {
  draft: ReservationDraft
  onChange: (changes: Partial<ReservationDraft>) => void
  /** Why the wizard came back here (a room was taken by someone else). */
  conflictMessage: string | null
  onNext: () => void
  /** The reservation being changed (HU-15): its own rooms count as free. */
  excludeReservationId?: number
  /** Dates outside these are disabled in the calendar and refused (HU-17). */
  dateLimits?: StayDateLimits
  /** The text of the button that moves on; «Continuar» in the wizard. */
  continueLabel?: string
  isContinuing?: boolean
}

function peopleText(count: number): string {
  return count === 1 ? '1 persona' : `${String(count)} personas`
}

/** Step 1: dates, rooms and the people in each one. Warns above the included capacity, blocks above the maximum. */
export function StayStep({
  draft,
  onChange,
  conflictMessage,
  onNext,
  excludeReservationId,
  dateLimits,
  continueLabel = 'Continuar',
  isContinuing = false,
}: StayStepProps) {
  const session = useSession(hotelSessionStore)
  const timeZone = session?.user.hotel_timezone ?? 'America/Mexico_City'
  const stay = stayOf(draft)
  const earliestCheckIn = dateLimits?.earliestCheckIn ?? hotelToday(timeZone)
  const withinLimits =
    stay === null ||
    dateLimits === undefined ||
    (stay.checkIn >= dateLimits.earliestCheckIn && stay.checkOut <= dateLimits.latestCheckOut)

  const availability = useQuery({
    queryKey: stay
      ? availabilityQueryKeys.search({
          checkIn: stay.checkIn,
          checkOut: stay.checkOut,
          guests: 1,
          locationId: '',
          roomTypeId: '',
          excludeReservationId,
        })
      : ['availability', 'idle'],
    queryFn: () =>
      fetchAvailability({
        checkIn: stay?.checkIn ?? '',
        checkOut: stay?.checkOut ?? '',
        guests: 1,
        locationId: '',
        roomTypeId: '',
        excludeReservationId,
      }),
    enabled: stay !== null && withinLimits,
    // The rooms must be the free ones of right now: never reuse an old answer.
    staleTime: 0,
  })

  const freeRooms = availability.data?.rooms ?? []
  const freeById = new Map(freeRooms.map((room) => [room.id, room]))
  const loaded = availability.data !== undefined
  const selectedIds = draft.rooms.map((room) => room.roomId)

  function toggleRoom(roomId: number) {
    if (selectedIds.includes(roomId)) {
      onChange({ rooms: draft.rooms.filter((room) => room.roomId !== roomId) })
      return
    }
    const room = freeById.get(roomId)
    if (!room) return
    onChange({
      rooms: [
        ...draft.rooms,
        {
          roomId,
          code: room.code,
          guests: Math.min(draft.defaultGuests, room.max_capacity),
        },
      ],
    })
  }

  function setGuests(roomId: number, guests: number) {
    onChange({
      rooms: draft.rooms.map((room) => (room.roomId === roomId ? { ...room, guests } : room)),
    })
  }

  function removeRoom(roomId: number) {
    onChange({ rooms: draft.rooms.filter((room) => room.roomId !== roomId) })
  }

  /** Remembers the codes of the rooms chosen from the address, so a room that is taken later can still be named. */
  function continueToGuest() {
    onChange({
      rooms: draft.rooms.map((room) => ({ ...room, code: freeById.get(room.roomId)?.code ?? room.code })),
    })
    onNext()
  }

  const levels = draft.rooms.map((room) => {
    const free = freeById.get(room.roomId)
    return free ? capacityLevel(free, room.guests) : 'taken'
  })
  const canContinue =
    stay !== null &&
    withinLimits &&
    loaded &&
    draft.rooms.length > 0 &&
    levels.every((level) => level === 'ok' || level === 'extra')
  const totalGuests = draft.rooms.reduce((sum, room) => sum + room.guests, 0)

  return (
    <section aria-labelledby="step-title" className={styles.stepBody}>
      <div id="step-title">
        <StepHeading autoFocus={conflictMessage !== null}>Habitaciones, fechas y personas</StepHeading>
      </div>
      {conflictMessage && (
        <Notice icon={TriangleAlert} role="alert" title="Cambió la disponibilidad">
          {conflictMessage} Tus datos siguen aquí: revisa las habitaciones y continúa.
        </Notice>
      )}
      <div className={styles.dateField}>
        <FormField
          label="Llegada y salida"
          help={dateLimits ? `${RANGE_HELP} ${dateLimits.explanation}` : RANGE_HELP}
          error={
            draft.range?.from && draft.range.to && stay === null
              ? `Elige una salida posterior a la llegada (máximo ${String(MAX_AVAILABILITY_NIGHTS)} noches).`
              : !withinLimits
                ? `Las fechas quedan fuera de lo permitido. ${dateLimits?.explanation ?? ''}`
                : undefined
          }
          required
        >
          <DateRangePicker
            value={draft.range}
            onChange={(range) => {
              onChange({ range })
            }}
            disabledDays={[
              { before: fromIsoDate(earliestCheckIn) },
              ...(dateLimits ? [{ after: fromIsoDate(dateLimits.latestCheckOut) }] : []),
            ]}
            aria-label="Llegada y salida"
          />
        </FormField>
      </div>

      {stay === null || !withinLimits ? (
        <p className={styles.hint}>Elige las fechas para ver las habitaciones libres.</p>
      ) : (
        <PageState
          isLoading={availability.isPending}
          isError={availability.isError}
          isEmpty={freeRooms.length === 0}
          empty={{
            icon: BedDouble,
            title: 'No hay habitaciones libres',
            description: 'Prueba con otras fechas.',
          }}
          onRetry={() => {
            void availability.refetch()
          }}
        >
          <h3 className={styles.subheading}>Habitaciones libres</h3>
          <AvailableRoomList
            rooms={freeRooms}
            nights={stay.nights}
            selectedIds={selectedIds.filter((id) => freeById.has(id))}
            onToggle={toggleRoom}
          />
        </PageState>
      )}

      {draft.rooms.length > 0 && loaded && (
        <section aria-label="Personas por habitación" className={styles.peopleSection}>
          <h3 className={styles.subheading}>Personas por habitación</h3>
          <ul className={styles.peopleList}>
            {draft.rooms.map((room) => (
              <RoomPeopleRow
                key={room.roomId}
                room={room}
                free={freeById.get(room.roomId)}
                onGuests={(guests) => {
                  setGuests(room.roomId, guests)
                }}
                onRemove={() => {
                  removeRoom(room.roomId)
                }}
              />
            ))}
          </ul>
          <p className={styles.totalPeople} role="status">
            {`Total: ${String(draft.rooms.length)} ${draft.rooms.length === 1 ? 'habitación' : 'habitaciones'}, ${peopleText(totalGuests)}.`}
          </p>
        </section>
      )}

      <div className={styles.footer}>
        <Button disabled={!canContinue} loading={isContinuing} onClick={continueToGuest}>
          {continueLabel}
        </Button>
      </div>
    </section>
  )
}

interface RoomPeopleRowProps {
  room: DraftRoom
  free: AvailableRoom | undefined
  onGuests: (guests: number) => void
  onRemove: () => void
}

function RoomPeopleRow({ room, free, onGuests, onRemove }: RoomPeopleRowProps) {
  const label = room.code ?? String(room.roomId)
  if (!free) {
    return (
      <li className={styles.peopleRow}>
        <Notice icon={TriangleAlert} role="alert" title={`Habitación ${label}`}>
          {ROOM_TAKEN_MESSAGE}
        </Notice>
        <Button variant="secondary" icon={X} onClick={onRemove}>
          {`Quitar la habitación ${label}`}
        </Button>
      </li>
    )
  }
  const level = capacityLevel(free, room.guests)
  const extra = Math.max(0, room.guests - free.included_capacity)
  return (
    <li className={styles.peopleRow}>
      <FormField
        label={`Personas en la habitación ${free.code}`}
        help={`Incluye ${String(free.included_capacity)}, máximo ${String(free.max_capacity)}.`}
        error={
          level === 'over'
            ? `La habitación ${free.code} admite máximo ${String(free.max_capacity)} personas.`
            : level === 'invalid'
              ? 'Indica al menos una persona.'
              : undefined
        }
      >
        <TextField
          type="number"
          inputMode="numeric"
          min={1}
          value={room.guests === 0 ? '' : String(room.guests)}
          onChange={(event) => {
            const parsed = Number(event.target.value)
            onGuests(Number.isInteger(parsed) && parsed > 0 ? parsed : 0)
          }}
        />
      </FormField>
      {level === 'extra' && (
        <p className={styles.extraWarning} role="status">
          <Users size={16} aria-hidden="true" />
          {`Se rebasa la capacidad incluida (${String(free.included_capacity)}): se cobrará ${extra === 1 ? '1 persona extra' : `${String(extra)} personas extra`} por noche.`}
        </p>
      )}
      <Button variant="ghost" icon={X} onClick={onRemove}>
        {`Quitar la habitación ${free.code}`}
      </Button>
    </li>
  )
}
