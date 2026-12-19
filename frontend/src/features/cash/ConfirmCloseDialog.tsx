import { Button, Modal } from '../../shared/design-system'
import { formatMxn } from '../../shared/format'
import type { CloseShiftInput } from './cash-api'
import { cashDifference } from './cash-difference'
import { DifferenceText } from './DifferenceText'

export interface ConfirmCloseDialogProps {
  /** What the user typed; `null` keeps the dialog closed. */
  pending: CloseShiftInput | null
  expectedCash: string
  isClosing: boolean
  onConfirm: () => void
  onCancel: () => void
}

/** Closing is final: it repeats the numbers and asks for confirmation before the cut is made. */
export function ConfirmCloseDialog({
  pending,
  expectedCash,
  isClosing,
  onConfirm,
  onCancel,
}: ConfirmCloseDialogProps) {
  const difference = pending ? cashDifference(pending.counted_cash, expectedCash) : null
  return (
    <Modal
      open={pending !== null}
      onOpenChange={(open) => {
        if (!open && !isClosing) onCancel()
      }}
      title="¿Cerrar el turno?"
      description="Al cerrarlo ya no podrás cobrar en este turno ni cambiar el corte."
      footer={
        <>
          <Button variant="secondary" onClick={onCancel} disabled={isClosing}>
            Cancelar
          </Button>
          <Button requiresConnection onClick={onConfirm} loading={isClosing}>
            Confirmar cierre
          </Button>
        </>
      }
    >
      {pending && (
        <dl>
          <div>
            <dt>Efectivo esperado</dt>
            <dd>{formatMxn(expectedCash)}</dd>
          </div>
          <div>
            <dt>Efectivo contado</dt>
            <dd>{formatMxn(pending.counted_cash)}</dd>
          </div>
          {difference !== null && (
            <div>
              <dt>Diferencia</dt>
              <dd>
                <DifferenceText difference={difference} />
              </dd>
            </div>
          )}
        </dl>
      )}
    </Modal>
  )
}
