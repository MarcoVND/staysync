import { useMutation, useQueryClient } from '@tanstack/react-query'
import { CircleCheck, LockKeyhole, Plus } from 'lucide-react'
import { useState } from 'react'
import { useNavigate } from 'react-router'

import { ApiError } from '../../shared/api'
import { hotelSessionStore, useSession } from '../../shared/auth'
import { Button, FormField, Modal, Select, useToast } from '../../shared/design-system'
import { Notice } from '../../shared/standalone'
import { useShellData } from '../../app/layouts/shell-data'
import { cashQueryKeys, type CashShiftRecord } from '../cash/cash-api'
import { OpenShiftDialog } from '../cash/OpenShiftDialog'
import { useCurrentShift } from '../cash/use-current-shift'
import { reservationQueryKeys } from '../reservations/reservations-api'
import {
  formatCents,
  hasErrors,
  lineToInput,
  MAX_PAYMENT_LINES,
  newLineDraft,
  toCents,
  totalChangeCents,
  totalCents,
  totalError,
  validateLine,
  type PaymentLineDraft,
  type PaymentLineErrors,
} from './payment-lines'
import { PaymentLineFieldset } from './PaymentLineFieldset'
import {
  isNoOpenShift,
  PAYMENT_CONCEPT_LABELS,
  receiptPath,
  registerPayment,
  type PaymentConcept,
  type RegisteredPayment,
} from './payments-api'
import styles from './PaymentDialog.module.css'

const FORM_ID = 'payment-form'
const LINE_FIELDS = ['amount', 'received', 'reference'] as const

const CONCEPT_OPTIONS = (Object.keys(PAYMENT_CONCEPT_LABELS) as PaymentConcept[]).map(
  (concept) => ({ value: concept, label: PAYMENT_CONCEPT_LABELS[concept] }),
)

export interface PaymentDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  reservation: { id: number; folio: string }
  /** The concept preselected from where the dialog was opened (deposit from the success screen). */
  initialConcept: PaymentConcept
  /** The amount to cover, prefilled in the first line (e.g. the deposit required). */
  suggestedAmount?: string
  /** What the reservation still owes: the total cannot exceed it. When unknown, the API decides. */
  balanceDue?: string
  /** The deposit that confirms the reservation: with it covered, the dialog says it will be confirmed. */
  depositToConfirm?: string
  /** The people of the check-in in progress (HU-18): the total may then reach the extra person charge. */
  checkInGuests?: { reservation_room_id: number; guests: number }[]
  /** Called once the payment is saved, with the receipt (the host can refresh its data). */
  onPaid?: (payment: RegisteredPayment) => void
}

/** «Registrar cobro»: lines by method (cash with live change, reference otherwise) and the receipt after saving. */
export function PaymentDialog(props: PaymentDialogProps) {
  // Mounted only while open, so every opening starts from a clean form.
  return props.open ? <PaymentDialogContent {...props} /> : null
}

function serverLineErrors(error: unknown, index: number): PaymentLineErrors {
  if (!(error instanceof ApiError)) return {}
  const errors: PaymentLineErrors = {}
  for (const field of LINE_FIELDS) {
    const message = error.fieldMessage(`lines.${String(index)}.${field}`)
    if (message) errors[field] = message
  }
  return errors
}

function PaymentDialogContent({
  onOpenChange,
  reservation,
  initialConcept,
  suggestedAmount,
  balanceDue,
  depositToConfirm,
  checkInGuests,
  onPaid,
}: PaymentDialogProps) {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { notify } = useToast()
  const session = useSession(hotelSessionStore)
  const shellData = useShellData()
  const shift = useCurrentShift()

  const [concept, setConcept] = useState<PaymentConcept>(initialConcept)
  const [lines, setLines] = useState<PaymentLineDraft[]>([newLineDraft(1, suggestedAmount ?? '')])
  const [nextKey, setNextKey] = useState(2)
  const [attempted, setAttempted] = useState(false)
  const [openShiftOpen, setOpenShiftOpen] = useState(false)
  const [paid, setPaid] = useState<RegisteredPayment | null>(null)

  const balanceCents = balanceDue === undefined ? null : toCents(balanceDue)
  const depositCents = depositToConfirm === undefined ? null : toCents(depositToConfirm)
  const total = totalCents(lines)
  const change = totalChangeCents(lines)
  // «Abrir turno» stores the new shift in the cache, which lifts the block by itself.
  const missingShift = shift.data === null

  const payment = useMutation({
    mutationFn: (): Promise<RegisteredPayment> =>
      registerPayment(reservation.id, {
        concept,
        lines: lines.map(lineToInput),
        ...(checkInGuests ? { check_in_guests: checkInGuests } : {}),
      }),
    onSuccess: async (registered) => {
      setPaid(registered)
      onPaid?.(registered)
      await queryClient.invalidateQueries({ queryKey: reservationQueryKeys.all })
    },
    onError: (error) => {
      if (isNoOpenShift(error)) {
        // The API knows better than the cache: there is no open shift.
        queryClient.setQueryData<CashShiftRecord | null>(cashQueryKeys.currentShift, null)
        return
      }
      if (error instanceof ApiError && error.status === 422) return
      notify({
        title: 'No se pudo registrar el cobro',
        description: 'Revisa tu conexión e inténtalo de nuevo.',
        tone: 'danger',
      })
    },
  })

  const lineErrors = lines.map((line, index): PaymentLineErrors => {
    const local = attempted ? validateLine(line) : {}
    return { ...serverLineErrors(payment.error, index), ...local }
  })
  const totalMessage =
    totalError(total, balanceCents) ??
    (payment.error instanceof ApiError ? (payment.error.fieldMessage('lines') ?? null) : null)
  const showTotalMessage = totalMessage !== null && (attempted || total > 0)
  const willConfirm = depositCents !== null && concept === 'deposit' && total >= depositCents && total > 0

  function patchLine(key: number, patch: Partial<PaymentLineDraft>) {
    payment.reset()
    setLines((current) => current.map((line) => (line.key === key ? { ...line, ...patch } : line)))
  }

  function addLine() {
    payment.reset()
    setLines((current) => [...current, newLineDraft(nextKey)])
    setNextKey((key) => key + 1)
  }

  function submit() {
    setAttempted(true)
    const invalid = lines.some((line) => hasErrors(validateLine(line)))
    if (invalid || totalError(total, balanceCents) !== null) return
    payment.mutate()
  }

  function close() {
    onOpenChange(false)
  }

  if (paid) {
    return (
      <Modal
        open
        onOpenChange={onOpenChange}
        title="Cobro registrado"
        description={`Comprobante ${paid.receipt_number} de la reservación ${reservation.folio}.`}
        footer={
          <>
            <Button variant="secondary" onClick={close}>
              Cerrar
            </Button>
            <Button
              onClick={() => {
                close()
                void navigate(receiptPath(paid.payment_id))
              }}
            >
              Ver comprobante
            </Button>
          </>
        }
      >
        <div className={styles.done}>
          <Notice icon={CircleCheck} tone="success" role="status" title={`Cobraste ${formatCents(toCents(paid.total) ?? 0)}`}>
            {toCents(paid.change_total) ? `Entrega de cambio: ${formatCents(toCents(paid.change_total) ?? 0)}. ` : ''}
            {`Saldo restante: ${formatCents(toCents(paid.remaining_balance) ?? 0)}.`}
          </Notice>
          {paid.reservation_confirmed && (
            <Notice icon={CircleCheck} tone="success" role="status">
              La reservación quedó <strong>Confirmada</strong>.
            </Notice>
          )}
        </div>
      </Modal>
    )
  }

  return (
    <>
      <Modal
        open
        onOpenChange={onOpenChange}
        title="Registrar cobro"
        description={`Reservación ${reservation.folio}. Puedes dividir el pago en varios métodos.`}
        footer={
          <>
            <Button variant="secondary" onClick={close}>
              Cancelar
            </Button>
            <Button
              type="submit"
              form={FORM_ID}
              loading={payment.isPending}
              disabled={missingShift}
            >
              Registrar cobro
            </Button>
          </>
        }
      >
        <form
          id={FORM_ID}
          noValidate
          className={styles.form}
          onSubmit={(event) => {
            event.preventDefault()
            submit()
          }}
        >
          {missingShift && (
            <Notice icon={LockKeyhole} title="Necesitas un turno de caja abierto para cobrar">
              <Button
                variant="secondary"
                onClick={() => {
                  setOpenShiftOpen(true)
                }}
              >
                Abrir turno
              </Button>
            </Notice>
          )}
          <FormField label="Concepto" required>
            <Select
              options={CONCEPT_OPTIONS}
              value={concept}
              onChange={(event) => {
                setConcept(event.target.value as PaymentConcept)
              }}
            />
          </FormField>
          {lines.map((line, index) => (
            <PaymentLineFieldset
              key={line.key}
              line={line}
              index={index}
              errors={lineErrors[index] ?? {}}
              canRemove={lines.length > 1}
              onChange={(patch) => {
                patchLine(line.key, patch)
              }}
              onRemove={() => {
                payment.reset()
                setLines((current) => current.filter((candidate) => candidate.key !== line.key))
              }}
            />
          ))}
          <div>
            <Button
              variant="ghost"
              icon={Plus}
              disabled={lines.length >= MAX_PAYMENT_LINES}
              onClick={addLine}
            >
              Agregar forma de pago
            </Button>
          </div>
          <dl className={styles.summary} aria-live="polite">
            {balanceCents !== null && (
              <div>
                <dt>Saldo pendiente</dt>
                <dd>{formatCents(balanceCents)}</dd>
              </div>
            )}
            <div>
              <dt>Total a cobrar</dt>
              <dd>{formatCents(total)}</dd>
            </div>
            <div>
              <dt>Cambio total</dt>
              <dd>{formatCents(change)}</dd>
            </div>
            {balanceCents !== null && (
              <div>
                <dt>Quedará por pagar</dt>
                <dd>{formatCents(Math.max(0, balanceCents - total))}</dd>
              </div>
            )}
          </dl>
          {showTotalMessage && (
            <p role="alert" className={styles.totalError}>
              {totalMessage}
            </p>
          )}
          {willConfirm && (
            <Notice icon={CircleCheck} tone="success" role="status">
              Este cobro cubre el anticipo: la reservación pasará a <strong>Confirmada</strong> y se
              enviará su confirmación.
            </Notice>
          )}
        </form>
      </Modal>
      <OpenShiftDialog
        open={openShiftOpen}
        onOpenChange={setOpenShiftOpen}
        selectedLocationId={shellData.selectedLocationId}
        userLocationId={session?.user.location_id ?? null}
      />
    </>
  )
}
