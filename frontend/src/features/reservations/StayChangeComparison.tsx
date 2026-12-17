import { Card, CardHeader } from '../../shared/design-system'
import { formatMxn } from '../../shared/format'
import type { StayChangeQuote } from './reservations-api'
import styles from './NewReservationPage.module.css'

/** «+$800.00» / «−$800.00» / «$0.00»: the sign says whether the stay costs more or less. */
function formatDifference(difference: string): string {
  const amount = Number(difference)
  if (amount === 0) return formatMxn(0)
  return `${amount > 0 ? '+' : '−'}${formatMxn(Math.abs(amount))}`
}

/** HU-15 changes the stay; HU-17 moves it to other dates carrying the deposit over. */
export type StayChangeKind = 'modify' | 'reschedule'

const PAID_LABELS: Record<StayChangeKind, string> = {
  modify: 'Pagado hasta ahora',
  reschedule: 'Anticipo pagado que se traslada',
}
const DESCRIPTIONS: Record<StayChangeKind, string> = {
  modify: 'Con las tarifas vigentes. Los pagos registrados se conservan.',
  reschedule:
    'Con las tarifas de las nuevas fechas. Los pagos registrados se trasladan a la nueva reservación.',
}

/** What the change does to the account: previous total, new total, difference, new deposit and what is still missing of it. */
export function StayChangeComparison({
  quote,
  kind = 'modify',
}: {
  quote: StayChangeQuote
  kind?: StayChangeKind
}) {
  const shortfall = Number(quote.deposit_shortfall)
  return (
    <Card>
      <CardHeader
        title={
          kind === 'reschedule' ? 'Comparación de la reprogramación' : 'Comparación del cambio'
        }
        description={DESCRIPTIONS[kind]}
      />
      <dl className={styles.totals}>
        <div>
          <dt>Total anterior</dt>
          <dd>{formatMxn(quote.previous_total)}</dd>
        </div>
        <div>
          <dt>Nuevo total</dt>
          <dd className={styles.grandTotal}>{formatMxn(quote.new_total)}</dd>
        </div>
        <div>
          <dt>Diferencia</dt>
          <dd className={styles.grandTotal}>{formatDifference(quote.difference)}</dd>
        </div>
        <div>
          <dt>{`Anticipo anterior (${String(Number(quote.deposit_percentage))} %)`}</dt>
          <dd>{formatMxn(quote.previous_deposit_required)}</dd>
        </div>
        <div>
          <dt>Nuevo anticipo</dt>
          <dd className={styles.grandTotal}>{formatMxn(quote.new_deposit_required)}</dd>
        </div>
        <div>
          <dt>{PAID_LABELS[kind]}</dt>
          <dd>{formatMxn(quote.paid_total)}</dd>
        </div>
        {shortfall > 0 && (
          <div>
            <dt>Falta para cubrir el anticipo</dt>
            <dd className={styles.grandTotal}>{formatMxn(shortfall)}</dd>
          </div>
        )}
      </dl>
    </Card>
  )
}
