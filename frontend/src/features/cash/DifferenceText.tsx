import { formatMxn } from '../../shared/format'
import { DIFFERENCE_LABELS, differenceKind } from './cash-difference'
import styles from './DifferenceText.module.css'

/** «Faltante $50.00» in red, «Sobrante $50.00» in amber or «Cuadra» in green: never by color alone. */
export function DifferenceText({ difference }: { difference: number }) {
  const kind = differenceKind(difference)
  return (
    <span className={styles[kind]} data-difference={kind}>
      {DIFFERENCE_LABELS[kind]}
      {kind !== 'even' && ` ${formatMxn(Math.abs(difference))}`}
    </span>
  )
}
