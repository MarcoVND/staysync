import { useMutation, useQueryClient } from '@tanstack/react-query'
import { TriangleAlert } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { useNavigate } from 'react-router'

import { ApiError, isConnectionError } from '../../shared/api'
import { Button } from '../../shared/design-system'
import { Notice } from '../../shared/standalone'
import { availabilityQueryKeys } from '../availability/availability-api'
import { LeaveDialog } from './LeaveDialog'
import { useLeaveGuard } from './use-leave-guard'
import { detailPath } from './reservation-paths'
import { StayChangeComparison, type StayChangeKind } from './StayChangeComparison'
import { StayStep, type StayDateLimits } from './StayStep'
import { RoomQuote } from './SummaryStep'
import {
  draftFromReservation,
  draftSnapshot,
  stayOf,
  stayRequestOf,
  type ReservationDraft,
} from './reservation-draft'
import {
  isRoomNotAvailable,
  reservationQueryKeys,
  TOTAL_BELOW_PAID_CODE,
  type ModifiedReservation,
  type ReservationDetail,
  type StayChangeQuote,
  type StayRequest,
} from './reservations-api'
import styles from './NewReservationPage.module.css'

const GUEST_WITHOUT_EMAIL_MESSAGE =
  'El huésped no tiene correo: no se le avisará del cambio. Avísale por otro medio.'
const QUOTE_FAILED_MESSAGE = 'No se pudo calcular el cambio. Inténtalo de nuevo en unos momentos.'
const SAVE_FAILED_MESSAGE = 'No se pudo guardar el cambio. Inténtalo de nuevo en unos momentos.'

/** The message of a refusal the API explains (422 or 409 with a code), or the generic one. */
function failureMessage(error: unknown, fallback: string): string {
  if (isConnectionError(error))
    return 'No hay conexión con el servidor. Revisa tu red e inténtalo de nuevo.'
  if (error instanceof ApiError && (error.status === 422 || error.status === 409)) {
    return error.message
  }
  return fallback
}

export interface StayChangeFormProps {
  reservation: ReservationDetail
  /** Which change this is: it words the comparison (HU-15 modify, HU-17 reschedule). */
  kind: StayChangeKind
  quote: (request: StayRequest) => Promise<StayChangeQuote>
  apply: (request: StayRequest) => Promise<ModifiedReservation>
  /** Called once the change is saved, after the caches were refreshed and leaving is allowed. */
  onApplied: (applied: ModifiedReservation) => void
  leaveTitle: string
  leaveDescription: string
  /** Limits on the dates the calendar offers (the validity of the deposit, HU-17). */
  dateLimits?: StayDateLimits
  /** Shown between the header and the form, e.g. the deadline of the validity. */
  intro?: ReactNode
  quoteLabel?: string
  applyLabel?: string
}

/**
 * The form of a change of stay: step 1 of the wizard filled in with the current stay, the
 * comparison with it and the button that saves (HU-15 modify and HU-17 reschedule share it).
 */
export function StayChangeForm({
  reservation,
  kind,
  quote: quoteStay,
  apply: applyStay,
  onApplied,
  leaveTitle,
  leaveDescription,
  dateLimits,
  intro,
  quoteLabel = 'Cotizar cambio',
  applyLabel = 'Aplicar cambio',
}: StayChangeFormProps) {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [draft, setDraft] = useState<ReservationDraft>(() => draftFromReservation(reservation))
  const [initialSnapshot] = useState(() => draftSnapshot(draft))
  const [quote, setQuote] = useState<StayChangeQuote | null>(null)
  const [conflictMessage, setConflictMessage] = useState<string | null>(null)

  const hasChanges = draftSnapshot(draft) !== initialSnapshot
  const { blocker, allowLeaving } = useLeaveGuard(hasChanges)
  const stay = stayOf(draft)

  /** A room was taken first: the capture stays and the free rooms are asked again. */
  function warnAboutConflict(message: string) {
    setQuote(null)
    setConflictMessage(message)
    void queryClient.invalidateQueries({ queryKey: availabilityQueryKeys.all })
  }

  const quoting = useMutation({
    mutationFn: quoteStay,
    onSuccess: setQuote,
    onError: (error) => {
      if (isRoomNotAvailable(error)) warnAboutConflict(error.message)
    },
  })

  const saving = useMutation({
    mutationFn: applyStay,
    onSuccess: (applied) => {
      void queryClient.invalidateQueries({
        queryKey: reservationQueryKeys.all,
      })
      void queryClient.invalidateQueries({
        queryKey: availabilityQueryKeys.all,
      })
      allowLeaving()
      onApplied(applied)
    },
    onError: (error) => {
      if (isRoomNotAvailable(error)) warnAboutConflict(error.message)
    },
  })

  function change(changes: Partial<ReservationDraft>) {
    // What was compared is no longer what is on the form.
    setQuote(null)
    quoting.reset()
    saving.reset()
    setDraft((current) => ({ ...current, ...changes }))
  }

  function compare() {
    if (!stay) return
    setConflictMessage(null)
    quoting.mutate(stayRequestOf(draft, stay))
  }

  function save() {
    if (!stay) return
    saving.mutate(stayRequestOf(draft, stay))
  }

  const quoteError =
    quoting.isError && !isRoomNotAvailable(quoting.error)
      ? failureMessage(quoting.error, QUOTE_FAILED_MESSAGE)
      : null
  const saveError =
    saving.isError && !isRoomNotAvailable(saving.error)
      ? failureMessage(saving.error, SAVE_FAILED_MESSAGE)
      : null
  const errorMessage = saveError ?? quoteError
  const belowPaid =
    (quoting.error instanceof ApiError && quoting.error.code === TOTAL_BELOW_PAID_CODE) ||
    (saving.error instanceof ApiError && saving.error.code === TOTAL_BELOW_PAID_CODE)

  return (
    <>
      <div className={styles.stepBody}>
        {intro}
        {reservation.guest_email === null && (
          <Notice icon={TriangleAlert} role="status">
            {GUEST_WITHOUT_EMAIL_MESSAGE}
          </Notice>
        )}
        <StayStep
          draft={draft}
          onChange={change}
          conflictMessage={conflictMessage}
          onNext={compare}
          excludeReservationId={reservation.id}
          continueLabel={quoteLabel}
          isContinuing={quoting.isPending}
          dateLimits={dateLimits}
        />
        {errorMessage && (
          <Notice
            icon={TriangleAlert}
            role="alert"
            tone="danger"
            title={belowPaid ? 'El nuevo total es menor a lo pagado' : undefined}
          >
            {errorMessage}
          </Notice>
        )}
        {quote && (
          <>
            <StayChangeComparison quote={quote} kind={kind} />
            {quote.rooms.map((room) => (
              <RoomQuote key={room.room_id} room={room} />
            ))}
            <div className={styles.footer}>
              <Button
                variant="secondary"
                disabled={saving.isPending}
                onClick={() => void navigate(detailPath(reservation.id))}
              >
                Cancelar
              </Button>
              <Button requiresConnection loading={saving.isPending} onClick={save}>
                {applyLabel}
              </Button>
            </div>
          </>
        )}
      </div>
      <LeaveDialog blocker={blocker} title={leaveTitle} description={leaveDescription}>
        Si sales ahora, los cambios no se guardarán.
      </LeaveDialog>
    </>
  )
}
