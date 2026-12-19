import { TriangleAlert } from 'lucide-react'

import { hotelSessionStore, useSession } from '../../shared/auth'
import { Button, Card, CardHeader, Table, type TableColumn } from '../../shared/design-system'
import { formatCalendarDate, formatDateTime, formatMxn } from '../../shared/format'
import { Notice } from '../../shared/standalone'
import { NO_EMAIL_MESSAGE } from '../guests/GuestForm'
import type { GuestChoice } from './GuestStep'
import {
  SOURCE_LABELS,
  type QuotedNight,
  type QuotedRoom,
  type ReservationQuote,
  type ReservationSource,
} from './reservations-api'
import { StepHeading } from './StepHeading'
import styles from './NewReservationPage.module.css'

export interface SummaryStepProps {
  quote: ReservationQuote
  guest: GuestChoice
  source: ReservationSource
  onBack: () => void
  onConfirm: () => void
  isSaving: boolean
  errorMessage: string | null
}

const NIGHT_COLUMNS: TableColumn<QuotedNight>[] = [
  { id: 'night', header: 'Noche', cell: (night) => formatCalendarDate(night.night) },
  {
    id: 'rate',
    header: 'Tarifa',
    align: 'end',
    cell: (night) =>
      night.season_name
        ? `${formatMxn(night.room_rate)} (${night.season_name})`
        : formatMxn(night.room_rate),
  },
  {
    id: 'extra',
    header: 'Personas extra',
    align: 'end',
    cell: (night) =>
      night.extra_persons === 0
        ? '—'
        : `${String(night.extra_persons)} × ${formatMxn(night.extra_person_rate)}`,
  },
  { id: 'total', header: 'Total', align: 'end', cell: (night) => formatMxn(night.total) },
]

function guestDetails(guest: GuestChoice): { name: string; contact: string; hasEmail: boolean } {
  const { full_name: name, phone, email } = guest.guest
  return {
    name,
    contact: [phone, email].filter(Boolean).join(' · '),
    hasEmail: Boolean(email),
  }
}

/** Step 3: what the API quoted, night by night, with the total, the deposit and when the hold ends. */
export function SummaryStep({
  quote,
  guest,
  source,
  onBack,
  onConfirm,
  isSaving,
  errorMessage,
}: SummaryStepProps) {
  const session = useSession(hotelSessionStore)
  const timeZone = session?.user.hotel_timezone ?? 'America/Mexico_City'
  const details = guestDetails(guest)
  const nightsText = quote.nights === 1 ? '1 noche' : `${String(quote.nights)} noches`

  return (
    <section aria-labelledby="step-title" className={styles.stepBody}>
      <div id="step-title">
        <StepHeading>Resumen de la reservación</StepHeading>
      </div>
      <Card>
        <CardHeader
          title="Estancia"
          description={`${formatCalendarDate(quote.check_in)} – ${formatCalendarDate(quote.check_out)} · ${nightsText}`}
        />
        <dl className={styles.facts}>
          <div>
            <dt>Huésped</dt>
            <dd>{details.name}</dd>
            <dd className={styles.guestMeta}>{details.contact}</dd>
          </div>
          <div>
            <dt>Origen</dt>
            <dd>{SOURCE_LABELS[source]}</dd>
          </div>
        </dl>
        {!details.hasEmail && (
          <Notice icon={TriangleAlert} role="status">
            {NO_EMAIL_MESSAGE}
          </Notice>
        )}
      </Card>

      {quote.rooms.map((room) => (
        <RoomQuote key={room.room_id} room={room} />
      ))}

      <Card>
        <CardHeader title="Total y anticipo" />
        <dl className={styles.totals}>
          <div>
            <dt>Total del hospedaje</dt>
            <dd className={styles.grandTotal}>{formatMxn(quote.total)}</dd>
          </div>
          <div>
            <dt>{`Anticipo (${String(Number(quote.deposit_percentage))} %)`}</dt>
            <dd className={styles.grandTotal}>{formatMxn(quote.deposit_required)}</dd>
          </div>
          <div>
            <dt>El apartado vence</dt>
            <dd>{formatDateTime(quote.hold_expires_at, timeZone)}</dd>
            <dd className={styles.guestMeta}>
              {`Si no se registra el anticipo en ${String(quote.hold_hours)} ${quote.hold_hours === 1 ? 'hora' : 'horas'}, las habitaciones se liberan.`}
            </dd>
          </div>
        </dl>
      </Card>

      {errorMessage && (
        <Notice icon={TriangleAlert} role="alert" tone="danger">
          {errorMessage}
        </Notice>
      )}
      <div className={styles.footer}>
        <Button variant="secondary" onClick={onBack} disabled={isSaving}>
          Atrás
        </Button>
        <Button requiresConnection loading={isSaving} onClick={onConfirm}>
          Crear reservación
        </Button>
      </div>
    </section>
  )
}

export function RoomQuote({ room }: { room: QuotedRoom }) {
  return (
    <Card>
      <CardHeader
        headingLevel={3}
        title={`Habitación ${room.code}`}
        description={`${room.room_type.name} · ${room.location.name} · ${String(room.guests)} ${room.guests === 1 ? 'persona' : 'personas'}`}
      />
      {room.exceeds_included_capacity && (
        <p className={styles.extraWarning} role="status">
          {`Rebasa la capacidad incluida (${String(room.included_capacity)}): ${String(room.extra_persons)} ${room.extra_persons === 1 ? 'persona extra' : 'personas extra'} por noche.`}
        </p>
      )}
      <Table
        caption={`Noches de la habitación ${room.code}`}
        columns={NIGHT_COLUMNS}
        rows={room.nights}
        getRowId={(night) => night.night}
      />
      <p className={styles.roomTotal}>
        {`Subtotal de la habitación ${room.code}: `}
        <strong>{formatMxn(room.total)}</strong>
      </p>
    </Card>
  )
}
