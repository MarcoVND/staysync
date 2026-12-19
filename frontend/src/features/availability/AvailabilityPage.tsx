import { useQuery } from '@tanstack/react-query'
import { BedDouble, CalendarPlus } from 'lucide-react'
import { useState } from 'react'
import { useNavigate } from 'react-router'

import { hotelSessionStore, useSession } from '../../shared/auth'
import { useFallbackPolling } from '../../shared/realtime'
import {
  Button,
  PageHeader,
  PageState,
  useIsDesktop,
  type SelectOption,
} from '../../shared/design-system'
import { roomTypeNameWithKind } from '../../shared/room-kind'
import { AvailabilityCalendar } from './AvailabilityCalendar'
import { AvailabilityFilterBar, type FilterValues } from './AvailabilityFilterBar'
import { AvailableRoomList } from './AvailableRoomList'
import {
  availabilityQueryKeys,
  fetchActiveLocations,
  fetchActiveRoomTypes,
  fetchAvailability,
  fetchCalendar,
  MAX_AVAILABILITY_NIGHTS,
  type AvailabilityFilters,
} from './availability-api'
import { addDaysToIso, fromIsoDate, hotelToday, nightsBetween, toIsoDate } from './availability-dates'
import { newReservationPath } from './new-reservation-path'
import styles from './AvailabilityPage.module.css'

type View = 'list' | 'calendar'

const DEFAULT_RANGE_NIGHTS = 14
const RANGE_ERROR = `Elige la llegada y una salida posterior (máximo ${String(MAX_AVAILABILITY_NIGHTS)} noches).`
const GUESTS_ERROR = 'Indica al menos una persona.'
const NO_FILTER_OPTION = (label: string): SelectOption => ({ value: '', label })

function initialValues(timeZone: string): FilterValues {
  const today = hotelToday(timeZone)
  return {
    range: {
      from: fromIsoDate(today),
      to: fromIsoDate(addDaysToIso(today, DEFAULT_RANGE_NIGHTS)),
    },
    guests: '1',
    locationId: '',
    roomTypeId: '',
  }
}

/** The filters the API understands, or `null` while the range or the people are incomplete. */
function toApiFilters(values: FilterValues): AvailabilityFilters | null {
  const { from, to } = values.range ?? {}
  const guests = Number(values.guests)
  if (!from || !to || !Number.isInteger(guests) || guests < 1) return null
  const checkIn = toIsoDate(from)
  const checkOut = toIsoDate(to)
  const nights = nightsBetween(checkIn, checkOut)
  if (nights < 1 || nights > MAX_AVAILABILITY_NIGHTS) return null
  return {
    checkIn,
    checkOut,
    guests,
    locationId: values.locationId,
    roomTypeId: values.roomTypeId,
  }
}

function rangeIsInvalid(values: FilterValues): boolean {
  const { from, to } = values.range ?? {}
  if (!from || !to) return true
  const nights = nightsBetween(toIsoDate(from), toIsoDate(to))
  return nights < 1 || nights > MAX_AVAILABILITY_NIGHTS
}

/** `/disponibilidad` (HU-12): which rooms are free, as a list (phone) or a calendar (computer). */
export function Component() {
  const navigate = useNavigate()
  const session = useSession(hotelSessionStore)
  const timeZone = session?.user.hotel_timezone ?? 'America/Mexico_City'
  const isDesktop = useIsDesktop()
  const [values, setValues] = useState<FilterValues>(() => initialValues(timeZone))
  const [chosenView, setChosenView] = useState<View | null>(null)
  const [selectedIds, setSelectedIds] = useState<number[]>([])

  const view: View = chosenView ?? (isDesktop ? 'calendar' : 'list')
  const filters = toApiFilters(values)

  const locations = useQuery({
    queryKey: availabilityQueryKeys.locations,
    queryFn: fetchActiveLocations,
  })
  const roomTypes = useQuery({
    queryKey: availabilityQueryKeys.roomTypes,
    queryFn: fetchActiveRoomTypes,
  })
  const refetchInterval = useFallbackPolling()
  const availability = useQuery({
    queryKey: filters ? availabilityQueryKeys.search(filters) : ['availability', 'idle'],
    queryFn: () => fetchAvailability(filters as AvailabilityFilters),
    enabled: filters !== null,
    refetchInterval,
  })
  const calendar = useQuery({
    queryKey: filters ? availabilityQueryKeys.calendar(filters) : ['availability', 'idle-calendar'],
    queryFn: () => fetchCalendar(filters as AvailabilityFilters),
    enabled: filters !== null && view === 'calendar',
    refetchInterval,
  })

  const freeRooms = availability.data?.rooms ?? []
  const freeRoomIds = new Set(freeRooms.map((room) => room.id))
  // A room that stopped being free after a filter change drops out of the selection.
  const selectedFreeIds = selectedIds.filter((roomId) => freeRoomIds.has(roomId))

  const locationOptions = [
    NO_FILTER_OPTION('Todas'),
    ...(locations.data ?? []).map((location) => ({
      value: String(location.id),
      label: location.name,
    })),
  ]
  const roomTypeOptions = [
    NO_FILTER_OPTION('Todos'),
    ...(roomTypes.data ?? []).map((roomType) => ({
      value: String(roomType.id),
      label: roomType.category
        ? roomTypeNameWithKind(roomType.name, roomType.category)
        : roomType.name,
    })),
  ]

  function toggleRoom(roomId: number) {
    setSelectedIds((current) =>
      current.includes(roomId) ? current.filter((id) => id !== roomId) : [...current, roomId],
    )
  }

  function createReservation() {
    if (!filters || selectedFreeIds.length === 0) return
    void navigate(
      newReservationPath({
        checkIn: filters.checkIn,
        checkOut: filters.checkOut,
        roomIds: selectedFreeIds,
        guests: filters.guests,
      }),
    )
  }

  const activeQuery = view === 'calendar' ? calendar : availability
  const hasNoRooms =
    view === 'calendar'
      ? (calendar.data?.locations.length ?? 0) === 0
      : freeRooms.length === 0
  const selectedCount = selectedFreeIds.length

  return (
    <>
      <PageHeader
        title="Disponibilidad"
        description="Consulta qué habitaciones están libres en un rango de fechas y reserva las que necesites."
        actions={
          <div className={styles.viewToggle} role="group" aria-label="Vista">
            <Button
              variant={view === 'list' ? 'primary' : 'secondary'}
              aria-pressed={view === 'list'}
              onClick={() => {
                setChosenView('list')
              }}
            >
              Lista
            </Button>
            <Button
              variant={view === 'calendar' ? 'primary' : 'secondary'}
              aria-pressed={view === 'calendar'}
              onClick={() => {
                setChosenView('calendar')
              }}
            >
              Calendario
            </Button>
          </div>
        }
      />
      <AvailabilityFilterBar
        values={values}
        locationOptions={locationOptions}
        roomTypeOptions={roomTypeOptions}
        rangeError={rangeIsInvalid(values) ? RANGE_ERROR : undefined}
        guestsError={
          Number.isInteger(Number(values.guests)) && Number(values.guests) >= 1
            ? undefined
            : GUESTS_ERROR
        }
        onChange={(changes) => {
          setValues((current) => ({ ...current, ...changes }))
        }}
      />
      {filters && (
        <p className={styles.summary} role="status">
          {availability.data
            ? `${String(freeRooms.length)} ${freeRooms.length === 1 ? 'habitación libre' : 'habitaciones libres'} para ${String(filters.guests)} ${filters.guests === 1 ? 'persona' : 'personas'}, ${String(availability.data.nights)} ${availability.data.nights === 1 ? 'noche' : 'noches'}.`
            : ''}
        </p>
      )}
      {filters && (
        <PageState
          isLoading={activeQuery.isPending || availability.isPending}
          isError={activeQuery.isError || availability.isError}
          isEmpty={hasNoRooms}
          empty={{
            icon: BedDouble,
            title:
              view === 'calendar'
                ? 'No hay habitaciones con estos filtros'
                : 'No hay habitaciones libres',
            description:
              view === 'calendar'
                ? 'Cambia la locación o el tipo de habitación.'
                : 'Prueba con otras fechas, menos personas u otra locación o tipo.',
          }}
          onRetry={() => {
            void availability.refetch()
            void calendar.refetch()
          }}
        >
          {view === 'calendar' && calendar.data ? (
            <AvailabilityCalendar
              calendar={calendar.data}
              freeRoomIds={freeRoomIds}
              selectedIds={selectedFreeIds}
              onToggle={toggleRoom}
            />
          ) : (
            <AvailableRoomList
              rooms={freeRooms}
              nights={availability.data?.nights ?? 0}
              selectedIds={selectedFreeIds}
              onToggle={toggleRoom}
            />
          )}
        </PageState>
      )}
      {selectedCount > 0 && (
        <div className={styles.selectionBar}>
          <p className={styles.selectionText} role="status">
            {selectedCount === 1
              ? '1 habitación seleccionada'
              : `${String(selectedCount)} habitaciones seleccionadas`}
          </p>
          <Button icon={CalendarPlus} onClick={createReservation}>
            Crear reservación
          </Button>
        </div>
      )}
    </>
  )
}
