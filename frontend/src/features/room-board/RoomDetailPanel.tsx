import { SidePanel, StatusBadge } from '../../shared/design-system'
import { formatCalendarDate } from '../../shared/format'
import { useCan } from '../../shared/auth'
import { ROOM_ACTIONS } from './room-actions'
import { CLEANING_STATUS_LABELS, MAINTENANCE_STATUS_LABELS, stayDates } from './room-board-labels'
import type { RoomBoardEntry } from './room-board-api'
import styles from './RoomBoard.module.css'

export interface RoomDetailPanelProps {
  /** The room to show; `null` keeps the panel closed. */
  room: RoomBoardEntry | null
  onClose: () => void
}

function Stay({ room }: { room: RoomBoardEntry }) {
  const { current_guest: guest, next_arrival: arrival } = room
  if (guest) {
    return (
      <section className={styles.panelSection} aria-labelledby="room-stay-title">
        <h3 id="room-stay-title">Reservación actual</h3>
        <dl className={styles.facts}>
          <dt>Folio</dt>
          <dd>{guest.folio}</dd>
          <dt>Huésped</dt>
          <dd>{guest.name}</dd>
          <dt>Fechas</dt>
          <dd>{stayDates(guest.check_in_date, guest.check_out_date)}</dd>
        </dl>
      </section>
    )
  }
  return (
    <section className={styles.panelSection} aria-labelledby="room-stay-title">
      <h3 id="room-stay-title">Próxima llegada</h3>
      {arrival ? (
        <dl className={styles.facts}>
          <dt>Folio</dt>
          <dd>{arrival.folio}</dd>
          <dt>Huésped</dt>
          <dd>{arrival.guest_name}</dd>
          <dt>Fechas</dt>
          <dd>{stayDates(arrival.check_in_date, arrival.check_out_date)}</dd>
        </dl>
      ) : (
        <p className={styles.muted}>No hay llegadas confirmadas para esta habitación.</p>
      )}
    </section>
  )
}

function Cleaning({ room }: { room: RoomBoardEntry }) {
  const task = room.cleaning_task
  return (
    <section className={styles.panelSection} aria-labelledby="room-cleaning-title">
      <h3 id="room-cleaning-title">Limpieza</h3>
      {task ? (
        <dl className={styles.facts}>
          <dt>Estado de la tarea</dt>
          <dd>{CLEANING_STATUS_LABELS[task.status]}</dd>
          <dt>Responsable</dt>
          <dd>{task.assignee?.full_name ?? 'Sin asignar'}</dd>
        </dl>
      ) : (
        <p className={styles.muted}>No hay una tarea de limpieza abierta.</p>
      )}
    </section>
  )
}

function Maintenance({ room }: { room: RoomBoardEntry }) {
  const { count, items } = room.open_maintenance_reports
  return (
    <section className={styles.panelSection} aria-labelledby="room-maintenance-title">
      <h3 id="room-maintenance-title">Mantenimiento</h3>
      {count === 0 ? (
        <p className={styles.muted}>No hay reportes de mantenimiento abiertos.</p>
      ) : (
        <>
          <p className={styles.muted}>
            {count === 1 ? '1 reporte abierto' : `${String(count)} reportes abiertos`}
            {count > items.length && ` (se muestran los ${String(items.length)} más recientes)`}
          </p>
          <ul className={styles.reports}>
            {items.map((report) => (
              <li key={report.id}>
                <p className={styles.reportText}>{report.description}</p>
                <p className={styles.muted}>
                  {MAINTENANCE_STATUS_LABELS[report.status]}
                  {report.blocks_room && ' · Impide usar la habitación'}
                  {' · '}
                  {formatCalendarDate(report.created_at.slice(0, 10))}
                </p>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  )
}

/**
 * The side panel of a room: its reservation (in the stay or the next arrival), the open cleaning
 * task and the open maintenance reports, with the actions of `ROOM_ACTIONS` at the bottom. A
 * bottom-sheet-like full-width panel on a phone (`SidePanel`); Esc, the close button and the
 * overlay close it and the focus goes back to the card.
 */
export function RoomDetailPanel({ room, onClose }: RoomDetailPanelProps) {
  const can = useCan()
  const actions = room
    ? ROOM_ACTIONS.map((action) => ({
        id: action.id,
        node: action.render({ room, can }),
      })).filter(({ node }) => node !== null)
    : []
  return (
    <SidePanel
      open={room !== null}
      onOpenChange={(open) => {
        if (!open) onClose()
      }}
      title={room ? `Habitación ${room.code}` : 'Habitación'}
      description={room ? `${room.room_type.name} · ${room.location.name}` : undefined}
      footer={
        actions.length > 0 ? (
          <div className={styles.actions} aria-label="Acciones de la habitación" role="group">
            {actions.map(({ id, node }) => (
              <span key={id}>{node}</span>
            ))}
          </div>
        ) : undefined
      }
    >
      {room && (
        <div className={styles.panelBody}>
          <StatusBadge kind="room" status={room.status} />
          <Stay room={room} />
          <Cleaning room={room} />
          <Maintenance room={room} />
        </div>
      )}
    </SidePanel>
  )
}
