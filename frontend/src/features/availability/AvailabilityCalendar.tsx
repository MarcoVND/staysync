import { format } from 'date-fns'
import { es } from 'date-fns/locale'
import { Link } from 'react-router'

import {
  Checkbox,
  classNames,
  RESERVATION_STATUS_APPEARANCE,
  StatusBadge,
} from '../../shared/design-system'
import { formatCalendarDate } from '../../shared/format'
import { RoomKindLabel } from '../../shared/room-kind'
import type { CalendarBooking, CalendarResponse, CalendarRoom } from './availability-api'
import { eachNight, fromIsoDate, placeBar } from './availability-dates'
import { reservationPath } from './new-reservation-path'
import styles from './AvailabilityCalendar.module.css'

export interface AvailabilityCalendarProps {
  calendar: CalendarResponse
  /** Ids of the rooms that are free for the whole range: only those can be selected. */
  freeRoomIds: ReadonlySet<number>
  selectedIds: readonly number[]
  onToggle: (roomId: number) => void
}

/** The statuses that can appear: a released reservation (cancelled, no-show) never holds a room. */
const LEGEND_STATUSES = ['pending_deposit', 'confirmed', 'in_house', 'completed'] as const

function barLabel(booking: CalendarBooking): string {
  const status = RESERVATION_STATUS_APPEARANCE[booking.status].label
  return `Reservación ${booking.folio}, ${booking.guest_name}, ${status}, del ${formatCalendarDate(booking.check_in)} al ${formatCalendarDate(booking.check_out)}`
}

function Bar({ booking, span, clippedStart, clippedEnd }: {
  booking: CalendarBooking
  span: number
  clippedStart: boolean
  clippedEnd: boolean
}) {
  const token = RESERVATION_STATUS_APPEARANCE[booking.status].token
  return (
    <td colSpan={span} className={styles.barCell}>
      <Link
        to={reservationPath(booking.reservation_id)}
        className={classNames(
          styles.bar,
          clippedStart && styles.clippedStart,
          clippedEnd && styles.clippedEnd,
        )}
        style={{ background: `var(${token}-bg)`, color: `var(${token}-fg)` }}
        aria-label={barLabel(booking)}
        title={barLabel(booking)}
      >
        <strong>{booking.folio}</strong>
        <span>{booking.guest_name}</span>
      </Link>
    </td>
  )
}

function RoomRow({
  room,
  nights,
  rangeStart,
  rangeEnd,
  isFree,
  isSelected,
  onToggle,
}: {
  room: CalendarRoom
  nights: readonly string[]
  rangeStart: string
  rangeEnd: string
  isFree: boolean
  isSelected: boolean
  onToggle: () => void
}) {
  const cells = []
  let cursor = 0
  const bars = [...room.bookings].sort((a, b) => a.check_in.localeCompare(b.check_in))
  const emptyCells = (from: number, to: number) => {
    for (let column = from; column < to; column += 1) {
      cells.push(<td key={`empty-${String(column)}`} className={styles.dayCell} />)
    }
  }
  for (const booking of bars) {
    const placement = placeBar(booking, rangeStart, rangeEnd)
    if (!placement || placement.startColumn < cursor) continue
    emptyCells(cursor, placement.startColumn)
    cells.push(<Bar key={booking.reservation_id} booking={booking} {...placement} />)
    cursor = placement.startColumn + placement.span
  }
  emptyCells(cursor, nights.length)

  return (
    <tr className={classNames(room.is_out_of_service && styles.outOfService)}>
      <th scope="row" className={styles.roomCell}>
        {isFree ? (
          <Checkbox
            label={<span className={styles.roomCode}>{room.code}</span>}
            checked={isSelected}
            onChange={onToggle}
          />
        ) : (
          <span className={styles.roomCode}>{room.code}</span>
        )}
        <RoomKindLabel name={room.room_type.name} category={room.room_type.category} />
        {room.is_out_of_service && <StatusBadge kind="room" status="out_of_service" />}
      </th>
      {cells}
    </tr>
  )
}

/** Rooms by location (rows) and nights (columns); reservations are bars of the color of their status. */
export function AvailabilityCalendar({
  calendar,
  freeRoomIds,
  selectedIds,
  onToggle,
}: AvailabilityCalendarProps) {
  const nights = eachNight(calendar.check_in, calendar.check_out)

  return (
    <div>
      <ul className={styles.legend} aria-label="Colores del calendario">
        {LEGEND_STATUSES.map((status) => {
          const { label, token } = RESERVATION_STATUS_APPEARANCE[status]
          return (
            <li key={status}>
              <span className={styles.swatch} style={{ background: `var(${token}-bg)` }} />
              {label}
            </li>
          )
        })}
        <li>
          <span className={classNames(styles.swatch, styles.outOfServiceSwatch)} />
          Fuera de servicio
        </li>
      </ul>
      <div className={styles.scroller} tabIndex={0} role="region" aria-label="Calendario de habitaciones">
        <table
          className={styles.table}
          style={{ '--nights': nights.length } as React.CSSProperties}
        >
          <caption className={styles.caption}>
            Reservaciones por habitación, una columna por noche
          </caption>
          <thead>
            <tr>
              <th scope="col" className={styles.cornerCell}>
                Habitación
              </th>
              {nights.map((night) => {
                const day = fromIsoDate(night)
                return (
                  <th
                    key={night}
                    scope="col"
                    className={styles.dayHeader}
                    title={formatCalendarDate(night)}
                    data-weekend={day.getDay() === 0 || day.getDay() === 6}
                  >
                    <span className={styles.weekday}>{format(day, 'EEE', { locale: es })}</span>
                    <span className={styles.dayNumber}>{format(day, 'd')}</span>
                    {(night === calendar.check_in || day.getDate() === 1) && (
                      <span className={styles.month}>{format(day, 'MMM', { locale: es })}</span>
                    )}
                  </th>
                )
              })}
            </tr>
          </thead>
          {calendar.locations.map((location) => (
            <tbody key={location.id}>
              <tr>
                <th scope="rowgroup" colSpan={nights.length + 1} className={styles.locationRow}>
                  {location.name}
                </th>
              </tr>
              {location.rooms.map((room) => (
                <RoomRow
                  key={room.id}
                  room={room}
                  nights={nights}
                  rangeStart={calendar.check_in}
                  rangeEnd={calendar.check_out}
                  isFree={freeRoomIds.has(room.id)}
                  isSelected={selectedIds.includes(room.id)}
                  onToggle={() => {
                    onToggle(room.id)
                  }}
                />
              ))}
            </tbody>
          ))}
        </table>
      </div>
    </div>
  )
}
