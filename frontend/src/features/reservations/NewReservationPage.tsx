import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { useBlocker, useSearchParams } from 'react-router'

import { ApiError, isConnectionError } from '../../shared/api'
import { Button, Modal, PageHeader } from '../../shared/design-system'
import { availabilityQueryKeys } from '../availability/availability-api'
import { guestsQueryKeys } from '../guests/guests-api'
import { GuestStep, type GuestChoice } from './GuestStep'
import { ReservationCreated } from './ReservationCreated'
import { StayStep } from './StayStep'
import { SummaryStep } from './SummaryStep'
import { WizardSteps } from './WizardSteps'
import {
  draftFromSearchParams,
  draftSnapshot,
  stayOf,
  stayRequestOf,
  type ReservationDraft,
} from './reservation-draft'
import {
  createReservation,
  isRoomNotAvailable,
  quoteReservation,
  type CreatedReservation,
  type ReservationQuote,
} from './reservations-api'
import styles from './NewReservationPage.module.css'

type Step = 1 | 2 | 3

export const LEAVE_TITLE = '¿Salir de la reservación?'
export const LEAVE_DESCRIPTION = 'Perderás lo que capturaste hasta ahora.'
const SAVE_FAILED_MESSAGE = 'No se pudo guardar la reservación. Inténtalo de nuevo en unos momentos.'
const QUOTE_FAILED_MESSAGE = 'No se pudo calcular el total. Inténtalo de nuevo en unos momentos.'

function failureMessage(error: unknown, fallback: string): string {
  if (isConnectionError(error)) return 'No hay conexión con el servidor. Revisa tu red e inténtalo de nuevo.'
  if (error instanceof ApiError && error.status === 422) return error.message
  return fallback
}

/** `/reservaciones/nueva` (HU-13): rooms and dates, guest and source, and the summary with the quote. */
export function Component() {
  const [searchParams] = useSearchParams()
  const queryClient = useQueryClient()
  const [draft, setDraft] = useState<ReservationDraft>(() => draftFromSearchParams(searchParams))
  const [initialSnapshot] = useState(() => draftSnapshot(draft))
  const [step, setStep] = useState<Step>(1)
  const [quote, setQuote] = useState<ReservationQuote | null>(null)
  const [guestChoice, setGuestChoice] = useState<GuestChoice | null>(null)
  const [created, setCreated] = useState<CreatedReservation | null>(null)
  const [conflictMessage, setConflictMessage] = useState<string | null>(null)

  const isDirty = created === null && (step > 1 || draftSnapshot(draft) !== initialSnapshot)
  const blocker = useBlocker(
    ({ currentLocation, nextLocation }) =>
      isDirty && currentLocation.pathname !== nextLocation.pathname,
  )

  useEffect(() => {
    if (!isDirty) return
    function warnBeforeUnload(event: BeforeUnloadEvent) {
      event.preventDefault()
    }
    window.addEventListener('beforeunload', warnBeforeUnload)
    return () => {
      window.removeEventListener('beforeunload', warnBeforeUnload)
    }
  }, [isDirty])

  function change(changes: Partial<ReservationDraft>) {
    setDraft((current) => ({ ...current, ...changes }))
  }

  /** A room was taken first: back to step 1 with everything captured, and the free rooms asked again. */
  function backToStayBecauseOfConflict(message: string) {
    setQuote(null)
    setStep(1)
    setConflictMessage(message)
    void queryClient.invalidateQueries({ queryKey: availabilityQueryKeys.all })
  }

  const quoting = useMutation({
    mutationFn: quoteReservation,
    onSuccess: (result) => {
      setQuote(result)
      setStep(3)
    },
    onError: (error) => {
      if (isRoomNotAvailable(error)) backToStayBecauseOfConflict(error.message)
    },
  })

  const saving = useMutation({
    mutationFn: createReservation,
    onSuccess: (reservation) => {
      setCreated(reservation)
      void queryClient.invalidateQueries({ queryKey: availabilityQueryKeys.all })
      void queryClient.invalidateQueries({ queryKey: guestsQueryKeys.all })
    },
    onError: (error) => {
      if (isRoomNotAvailable(error)) backToStayBecauseOfConflict(error.message)
    },
  })

  const stay = stayOf(draft)

  function continueFromStay() {
    setConflictMessage(null)
    setStep(2)
  }

  function continueFromGuest(choice: GuestChoice) {
    if (!stay) return
    setGuestChoice(choice)
    quoting.mutate(stayRequestOf(draft, stay))
  }

  function confirm() {
    if (!stay || !guestChoice || draft.source === '') return
    const request = {
      ...stayRequestOf(draft, stay),
      source: draft.source,
      ...(guestChoice.kind === 'existing'
        ? { guest_id: guestChoice.guest.id }
        : { guest: guestChoice.guest }),
    }
    saving.mutate(request)
  }

  return (
    <>
      <PageHeader
        title="Nueva reservación"
        description="Aparta una o varias habitaciones para un huésped, sin riesgo de sobreventa."
      />
      {created ? (
        <ReservationCreated reservation={created} />
      ) : (
        <>
          <WizardSteps current={step} />
          {step === 1 && (
            <StayStep
              draft={draft}
              onChange={change}
              conflictMessage={conflictMessage}
              onNext={continueFromStay}
            />
          )}
          {step === 2 && (
            <GuestStep
              draft={draft}
              onChange={change}
              onNext={continueFromGuest}
              onBack={() => {
                quoting.reset()
                setStep(1)
              }}
              isLoading={quoting.isPending}
              errorMessage={
                quoting.isError && !isRoomNotAvailable(quoting.error)
                  ? failureMessage(quoting.error, QUOTE_FAILED_MESSAGE)
                  : null
              }
            />
          )}
          {step === 3 && quote && guestChoice && draft.source !== '' && (
            <SummaryStep
              quote={quote}
              guest={guestChoice}
              source={draft.source}
              onBack={() => {
                saving.reset()
                setStep(2)
              }}
              onConfirm={confirm}
              isSaving={saving.isPending}
              errorMessage={
                saving.isError && !isRoomNotAvailable(saving.error)
                  ? failureMessage(saving.error, SAVE_FAILED_MESSAGE)
                  : null
              }
            />
          )}
        </>
      )}
      <Modal
        open={blocker.state === 'blocked'}
        onOpenChange={(open) => {
          if (!open) blocker.reset?.()
        }}
        title={LEAVE_TITLE}
        description={LEAVE_DESCRIPTION}
        footer={
          <>
            <Button
              variant="secondary"
              onClick={() => {
                blocker.reset?.()
              }}
            >
              Seguir editando
            </Button>
            <Button
              variant="danger"
              onClick={() => {
                blocker.proceed?.()
              }}
            >
              Salir
            </Button>
          </>
        }
      >
        <p className={styles.leaveText}>Si sales ahora, la reservación no se guardará.</p>
      </Modal>
    </>
  )
}
