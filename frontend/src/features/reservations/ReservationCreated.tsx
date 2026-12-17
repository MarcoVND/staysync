import { CircleCheck, TriangleAlert } from 'lucide-react'
import { useState } from 'react'
import { useNavigate } from 'react-router'

import { hotelSessionStore, useSession } from '../../shared/auth'
import { Button, Card, StatusBadge } from '../../shared/design-system'
import { formatDateTime, formatMxn } from '../../shared/format'
import { Notice } from '../../shared/standalone'
import { NO_EMAIL_MESSAGE } from '../guests/GuestForm'
import { reservationPath } from '../availability/new-reservation-path'
import { PaymentDialog } from '../payments/PaymentDialog'
import type { CreatedReservation } from './reservations-api'
import { StepHeading } from './StepHeading'
import styles from './NewReservationPage.module.css'

/** What the receptionist sees once the reservation exists: folio, status and deposit, and what to do next. */
export function ReservationCreated({ reservation }: { reservation: CreatedReservation }) {
  const navigate = useNavigate()
  const session = useSession(hotelSessionStore)
  const timeZone = session?.user.hotel_timezone ?? 'America/Mexico_City'
  const [paymentOpen, setPaymentOpen] = useState(false)
  const [confirmed, setConfirmed] = useState(false)
  const status = confirmed ? 'confirmed' : reservation.status

  return (
    <section aria-labelledby="step-title" className={styles.stepBody}>
      <div id="step-title">
        <StepHeading>Reservación creada</StepHeading>
      </div>
      <Card>
        <p className={styles.successLine}>
          <CircleCheck size={24} aria-hidden="true" />
          <span>
            Folio <strong className={styles.folio}>{reservation.folio}</strong>
          </span>
        </p>
        <dl className={styles.totals}>
          <div>
            <dt>Estado</dt>
            <dd>
              <StatusBadge kind="reservation" status={status} />
            </dd>
          </div>
          <div>
            <dt>Anticipo por registrar</dt>
            <dd className={styles.grandTotal}>{formatMxn(reservation.deposit_required)}</dd>
            <dd className={styles.guestMeta}>{`Total del hospedaje: ${formatMxn(reservation.total)}`}</dd>
          </div>
          <div>
            <dt>El apartado vence</dt>
            <dd>{formatDateTime(reservation.hold_expires_at, timeZone)}</dd>
          </div>
        </dl>
        {reservation.guest.email === null && (
          <Notice icon={TriangleAlert} role="status">
            {NO_EMAIL_MESSAGE}
          </Notice>
        )}
      </Card>
      <div className={styles.footer}>
        <Button
          variant="secondary"
          onClick={() => {
            void navigate(reservationPath(reservation.id))
          }}
        >
          Ver reservación
        </Button>
        {!confirmed && (
          <Button
            onClick={() => {
              setPaymentOpen(true)
            }}
          >
            Registrar anticipo ahora
          </Button>
        )}
      </div>
      <PaymentDialog
        open={paymentOpen}
        onOpenChange={setPaymentOpen}
        reservation={{ id: reservation.id, folio: reservation.folio }}
        initialConcept="deposit"
        suggestedAmount={reservation.deposit_required}
        balanceDue={reservation.total}
        depositToConfirm={reservation.deposit_required}
        onPaid={(payment) => {
          if (payment.reservation_confirmed) setConfirmed(true)
        }}
      />
    </section>
  )
}
