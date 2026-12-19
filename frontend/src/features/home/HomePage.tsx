import { hotelSessionStore, useCan, useSession } from '../../shared/auth'
import { PageHeader, PageState } from '../../shared/design-system'
import { formatCalendarDate, formatDate } from '../../shared/format'
import { useShellData } from '../../app/layouts/shell-data'
import { CashShiftCard } from './CashShiftCard'
import { HoldCountdown } from './HoldCountdown'
import { PanelReservationList, type PanelAction } from './PanelReservationList'
import { RoomStatusCard } from './RoomStatusCard'
import { useDailyPanel } from './use-daily-panel'
import styles from './HomePage.module.css'

const DEFAULT_TIME_ZONE = 'America/Mexico_City'

const CHECK_IN_ACTION: PanelAction = {
  label: 'Check-in',
  to: (reservation) => `/reservaciones/${String(reservation.id)}/check-in`,
}
const CHECK_OUT_ACTION: PanelAction = {
  label: 'Check-out',
  to: (reservation) => `/reservaciones/${String(reservation.id)}/check-out`,
}

/**
 * `/`: what happens today at the hotel, to attend the urgent first (HU-45): late arrivals and holds
 * about to end, then today's arrivals and departures, the rooms by state and the shift of the user.
 * It follows the location chosen in the top bar and refreshes by itself (`useDailyPanel`).
 */
export function Component() {
  const session = useSession(hotelSessionStore)
  const can = useCan()
  const { selectedLocationId } = useShellData()
  const panel = useDailyPanel(selectedLocationId)
  const timeZone = session?.user.hotel_timezone ?? DEFAULT_TIME_ZONE
  const data = panel.data
  const canCheckInAndOut = can('reservations')

  return (
    <>
      <PageHeader
        title="Inicio"
        description={
          data
            ? `Hoy, ${formatCalendarDate(data.date)}. Lo que pasa hoy en el hotel.`
            : `Hoy, ${formatDate(new Date(), timeZone)}. Lo que pasa hoy en el hotel.`
        }
      />
      <PageState
        isLoading={panel.isPending}
        // A failed refresh keeps showing the last data it has.
        isError={panel.isError && data === undefined}
        errorMessage="No pudimos cargar el panel del día. Inténtalo de nuevo."
        onRetry={() => void panel.refetch()}
      >
        {data && (
          <div className={styles.grid}>
            <PanelReservationList
              urgent
              title="Llegadas atrasadas"
              description="Debían llegar en días anteriores y no tienen check-in."
              emptyMessage="No hay llegadas atrasadas."
              reservations={data.overdue_arrivals}
              detail={(reservation) =>
                `Debía llegar el ${formatCalendarDate(reservation.check_in_date)}`
              }
              action={canCheckInAndOut ? CHECK_IN_ACTION : null}
            />
            <PanelReservationList
              urgent
              title="Apartados por vencer"
              description="Esperan su anticipo y el apartado termina hoy o en pocas horas."
              emptyMessage="Ningún apartado vence pronto."
              reservations={data.expiring_holds}
              detail={(reservation) =>
                reservation.hold_expires_at ? (
                  <HoldCountdown expiresAt={reservation.hold_expires_at} />
                ) : null
              }
            />
            <PanelReservationList
              title="Llegadas de hoy"
              description="Reservaciones que entran hoy y aún no tienen check-in."
              emptyMessage="No hay llegadas para hoy."
              reservations={data.arrivals}
              detail={(reservation) =>
                `Estancia ${formatCalendarDate(reservation.check_in_date)} – ${formatCalendarDate(reservation.check_out_date)}`
              }
              action={canCheckInAndOut ? CHECK_IN_ACTION : null}
              appliesTo={(reservation) => reservation.status === 'confirmed'}
            />
            <PanelReservationList
              title="Salidas de hoy"
              description="Huéspedes que salen hoy, con lo que deben pagar."
              emptyMessage="No hay salidas para hoy."
              reservations={data.departures}
              detail={(reservation) =>
                `Sale el ${formatCalendarDate(reservation.check_out_date)}`
              }
              action={canCheckInAndOut ? CHECK_OUT_ACTION : null}
            />
            <RoomStatusCard counts={data.room_status_counts} />
            <CashShiftCard
              shift={data.my_cash_shift}
              timeZone={timeZone}
              canOpenCash={can('cash_register')}
            />
          </div>
        )}
      </PageState>
    </>
  )
}
