import { ButtonLink, Card, CardHeader } from '../../shared/design-system'
import { formatDateTime, formatMxn } from '../../shared/format'
import type { PanelCashShift } from './daily-panel-api'
import styles from './HomePage.module.css'

const CASH_PATH = '/caja'

export interface CashShiftCardProps {
  shift: PanelCashShift | null
  timeZone: string
  /** The role can open the cash register: the card links to it. */
  canOpenCash: boolean
}

/** The shift of the signed-in user: when it started, the cash it should hold and everything collected. */
export function CashShiftCard({ shift, timeZone, canOpenCash }: CashShiftCardProps) {
  return (
    <Card aria-label="Mi turno de caja">
      <CardHeader title="Mi turno de caja" description="Solo el tuyo, no el de otra persona." />
      {shift === null ? (
        <p className={styles.empty}>No tienes un turno abierto.</p>
      ) : (
        <>
          <p className={styles.meta}>
            Abierto desde {formatDateTime(shift.opened_at, timeZone)} · {shift.location_name}
          </p>
          <dl className={styles.amounts}>
            <div>
              <dt>Efectivo esperado</dt>
              <dd>{formatMxn(shift.expected_cash)}</dd>
            </div>
            <div>
              <dt>Total cobrado</dt>
              <dd>{formatMxn(shift.total_collected)}</dd>
            </div>
          </dl>
        </>
      )}
      {canOpenCash && (
        <ButtonLink to={CASH_PATH} variant="secondary" className={styles.cardAction}>
          {shift === null ? 'Abrir turno en caja' : 'Ir a mi turno'}
        </ButtonLink>
      )}
    </Card>
  )
}
