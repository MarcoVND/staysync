import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Lock, Printer, Wallet } from 'lucide-react'
import { useState } from 'react'

import { ApiError } from '../../shared/api'
import { hotelSessionStore, useSession } from '../../shared/auth'
import {
  Button,
  ButtonLink,
  Card,
  CardHeader,
  EmptyState,
  PageHeader,
  PageState,
  useToast,
} from '../../shared/design-system'
import { formatDateTime, formatTime } from '../../shared/format'
import {
  CASH_CUTS_PATH,
  cashQueryKeys,
  closeCashShift,
  fetchShiftDetail,
  type CashShiftDetail,
  type CashShiftRecord,
  type CloseShiftInput,
} from './cash-api'
import { CashCutSheet } from './CashCutSheet'
import { CloseShiftForm } from './CloseShiftForm'
import { ConfirmCloseDialog } from './ConfirmCloseDialog'
import { OpenShiftDialog } from './OpenShiftDialog'
import { ShiftPaymentsList } from './ShiftPaymentsList'
import { ShiftTotals } from './ShiftTotals'
import { useCurrentShift } from './use-current-shift'
import styles from './MyShiftPage.module.css'

const CONNECTION_MESSAGE = 'Revisa tu conexión e inténtalo de nuevo.'

function isCloseFieldError(error: unknown): boolean {
  return error instanceof ApiError && error.status === 422
}

/**
 * `/caja` «Mi turno»: the payments of the open shift with its totals by method and the expected
 * cash, the cut with the difference computed while the user types, and the printable summary
 * once the shift is closed (HU-23).
 */
export function Component() {
  const queryClient = useQueryClient()
  const { notify } = useToast()
  const session = useSession(hotelSessionStore)
  const timeZone = session?.user.hotel_timezone ?? 'America/Mexico_City'
  const hotelName = session?.user.hotel_name ?? ''

  const current = useCurrentShift()
  const shift = current.data ?? null
  const detail = useQuery({
    queryKey: cashQueryKeys.shift(shift?.id ?? 0),
    queryFn: () => fetchShiftDetail(shift?.id ?? 0),
    enabled: shift !== null,
  })

  const [confirming, setConfirming] = useState<CloseShiftInput | null>(null)
  const [closed, setClosed] = useState<CashShiftDetail | null>(null)
  const [openingShift, setOpeningShift] = useState(false)

  const closing = useMutation({
    mutationFn: (input: CloseShiftInput) => closeCashShift(shift?.id ?? 0, input),
    onSuccess: async (result) => {
      setConfirming(null)
      setClosed(result)
      queryClient.setQueryData<CashShiftRecord | null>(cashQueryKeys.currentShift, null)
      notify({ title: 'Turno cerrado', description: 'El corte quedó guardado.', tone: 'success' })
      await queryClient.invalidateQueries({ queryKey: cashQueryKeys.currentShift })
    },
    onError: async (error) => {
      setConfirming(null)
      if (isCloseFieldError(error)) return
      if (error instanceof ApiError && error.status === 409) {
        notify({ title: 'Este turno ya estaba cerrado', tone: 'info' })
        await queryClient.invalidateQueries({ queryKey: cashQueryKeys.currentShift })
        return
      }
      notify({
        title: 'No se pudo cerrar el turno',
        description:
          error instanceof ApiError && error.status === 403
            ? 'Solo quien abrió el turno puede cerrarlo.'
            : CONNECTION_MESSAGE,
        tone: 'danger',
      })
    },
  })

  if (closed) {
    return (
      <ClosedShift
        detail={closed}
        hotelName={hotelName}
        timeZone={timeZone}
        onDone={() => {
          setClosed(null)
        }}
      />
    )
  }

  return (
    <>
      <PageHeader
        title="Mi turno"
        description="Tus cobros del turno abierto, los totales por método y el corte de caja."
        actions={
          <ButtonLink to={CASH_CUTS_PATH} variant="secondary">
            Cortes
          </ButtonLink>
        }
      />
      <PageState
        isLoading={current.isPending}
        isError={current.isError}
        onRetry={() => {
          void current.refetch()
        }}
        errorMessage="No pudimos cargar tu turno. Inténtalo de nuevo."
      >
        {shift === null ? (
          <>
            <EmptyState
              icon={Lock}
              title="No tienes un turno abierto"
              description="Abre tu turno con el fondo inicial para poder cobrar."
              action={
                <Button
                  onClick={() => {
                    setOpeningShift(true)
                  }}
                >
                  Abrir turno
                </Button>
              }
            />
            <OpenShiftDialog
              open={openingShift}
              onOpenChange={setOpeningShift}
              selectedLocationId={null}
              userLocationId={session?.user.location_id ?? null}
            />
          </>
        ) : (
          <div className={styles.page}>
            <p className={styles.shiftInfo}>
              {shift.location_name} · abierto desde {formatTime(shift.opened_at, timeZone)}
            </p>
            <PageState
              isLoading={detail.isPending}
              isError={detail.isError}
              onRetry={() => {
                void detail.refetch()
              }}
              errorMessage="No pudimos cargar los cobros del turno. Inténtalo de nuevo."
            >
              {detail.data && (
                <>
                  <ShiftTotals summary={detail.data.summary} />
                  <Card>
                    <CardHeader
                      title="Cobros del turno"
                      description={`${String(detail.data.payments.length)} en este turno`}
                    />
                    {detail.data.payments.length === 0 ? (
                      <p className={styles.empty}>Todavía no has registrado cobros en este turno.</p>
                    ) : (
                      <ShiftPaymentsList payments={detail.data.payments} timeZone={timeZone} />
                    )}
                  </Card>
                  <Card>
                    <CardHeader
                      title="Corte de caja"
                      description="Cuenta el efectivo al terminar tu turno. El corte no se puede cambiar después."
                    />
                    <CloseShiftForm
                      expectedCash={detail.data.summary.expected_cash}
                      serverError={closing.error}
                      onSubmit={setConfirming}
                    />
                  </Card>
                  <ConfirmCloseDialog
                    pending={confirming}
                    expectedCash={detail.data.summary.expected_cash}
                    isClosing={closing.isPending}
                    onConfirm={() => {
                      if (confirming) closing.mutate(confirming)
                    }}
                    onCancel={() => {
                      setConfirming(null)
                    }}
                  />
                </>
              )}
            </PageState>
          </div>
        )}
      </PageState>
    </>
  )
}

interface ClosedShiftProps {
  detail: CashShiftDetail
  hotelName: string
  timeZone: string
  onDone: () => void
}

/** The cut is made: the printable summary, with a button to print it and the way to the history. */
function ClosedShift({ detail, hotelName, timeZone, onDone }: ClosedShiftProps) {
  return (
    <>
      <div className={styles.screenOnly}>
        <PageHeader
          title="Turno cerrado"
          description={
            detail.shift.closed_at
              ? `Corte de ${detail.shift.location_name}, ${formatDateTime(detail.shift.closed_at, timeZone)}.`
              : undefined
          }
          actions={
            <>
              <Button
                icon={Printer}
                onClick={() => {
                  window.print()
                }}
              >
                Imprimir resumen
              </Button>
              <ButtonLink to={CASH_CUTS_PATH} variant="secondary">
                Ver cortes
              </ButtonLink>
              <Button variant="secondary" icon={Wallet} onClick={onDone}>
                Listo
              </Button>
            </>
          }
        />
      </div>
      <CashCutSheet detail={detail} hotelName={hotelName} timeZone={timeZone} />
    </>
  )
}
