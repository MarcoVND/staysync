import { Trash2 } from 'lucide-react'

import { FormField, IconButton, Select, TextField } from '../../shared/design-system'
import { formatCents, lineChangeCents, type PaymentLineDraft, type PaymentLineErrors } from './payment-lines'
import { PAYMENT_METHOD_LABELS, type PaymentMethod } from './payments-api'
import styles from './PaymentDialog.module.css'

const METHOD_OPTIONS = (Object.keys(PAYMENT_METHOD_LABELS) as PaymentMethod[]).map((method) => ({
  value: method,
  label: PAYMENT_METHOD_LABELS[method],
}))

export interface PaymentLineFieldsetProps {
  line: PaymentLineDraft
  /** Position in the list, from 0: only for the name of the group. */
  index: number
  errors: PaymentLineErrors
  canRemove: boolean
  onChange: (patch: Partial<PaymentLineDraft>) => void
  onRemove: () => void
}

/** One method of the payment: amount and, by method, the cash received (with live change) or the reference. */
export function PaymentLineFieldset({
  line,
  index,
  errors,
  canRemove,
  onChange,
  onRemove,
}: PaymentLineFieldsetProps) {
  const isCash = line.method === 'cash'
  return (
    <fieldset className={styles.line}>
      <legend className={styles.legend}>{`Forma de pago ${String(index + 1)}`}</legend>
      <div className={styles.lineGrid}>
        <FormField label="Método">
          <Select
            options={METHOD_OPTIONS}
            value={line.method}
            onChange={(event) => {
              onChange({ method: event.target.value as PaymentMethod })
            }}
          />
        </FormField>
        <FormField label="Monto (MXN)" error={errors.amount} required>
          <TextField
            inputMode="decimal"
            autoComplete="off"
            value={line.amount}
            onChange={(event) => {
              onChange({ amount: event.target.value })
            }}
          />
        </FormField>
        {isCash ? (
          <FormField
            label="Recibido (MXN)"
            error={errors.received}
            help="Si lo dejas vacío, se toma el monto exacto."
          >
            <TextField
              inputMode="decimal"
              autoComplete="off"
              value={line.received}
              onChange={(event) => {
                onChange({ received: event.target.value })
              }}
            />
          </FormField>
        ) : (
          <FormField label="Referencia" error={errors.reference} required>
            <TextField
              autoComplete="off"
              maxLength={80}
              value={line.reference}
              onChange={(event) => {
                onChange({ reference: event.target.value })
              }}
            />
          </FormField>
        )}
        {canRemove && (
          <IconButton
            icon={Trash2}
            label={`Quitar forma de pago ${String(index + 1)}`}
            className={styles.remove}
            onClick={onRemove}
          />
        )}
      </div>
      {isCash && (
        <p className={styles.change} aria-live="polite">
          Cambio: <strong>{formatCents(lineChangeCents(line))}</strong>
        </p>
      )}
    </fieldset>
  )
}
