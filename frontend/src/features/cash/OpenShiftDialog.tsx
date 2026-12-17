import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { TriangleAlert } from 'lucide-react'
import { useNavigate } from 'react-router'

import { ApiError } from '../../shared/api'
import { Button, Modal, Spinner, useToast } from '../../shared/design-system'
import { Notice } from '../../shared/standalone'
import {
  CASH_SHIFT_ALREADY_OPEN,
  cashQueryKeys,
  fetchShiftLocations,
  MY_SHIFT_PATH,
  openCashShift,
  type CashShiftRecord,
  type ShiftLocation,
} from './cash-api'
import { OpenShiftForm } from './OpenShiftForm'
import { OPEN_SHIFT_FORM_FIELDS } from './open-shift-schema'

const FORM_ID = 'open-shift-form'

export interface OpenShiftDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  /** The location selected in the top bar: the one the form offers first. */
  selectedLocationId: number | null
  /** The location of the signed-in user, used when nothing is selected. */
  userLocationId: number | null
}

function isAlreadyOpen(error: unknown): error is ApiError {
  return error instanceof ApiError && error.status === 409 && error.code === CASH_SHIFT_ALREADY_OPEN
}

/** The selected location, else the user's own, else the only one; none when the user must choose. */
function defaultLocationOf(
  available: readonly ShiftLocation[],
  candidates: readonly (number | null)[],
): number | null {
  const chosen = candidates.find((id) => available.some((location) => location.id === id))
  return chosen ?? (available.length === 1 ? (available[0]?.id ?? null) : null)
}

function isFieldError(error: unknown): boolean {
  return error instanceof ApiError && OPEN_SHIFT_FORM_FIELDS.some((f) => error.fieldMessage(f))
}

/** «Abrir turno»: asks for the location and the opening float. A second opening goes to «Mi turno». */
export function OpenShiftDialog({
  open,
  onOpenChange,
  selectedLocationId,
  userLocationId,
}: OpenShiftDialogProps) {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const { notify } = useToast()

  const locations = useQuery({
    queryKey: cashQueryKeys.locations,
    queryFn: fetchShiftLocations,
    enabled: open,
  })

  const opening = useMutation({
    mutationFn: openCashShift,
    onSuccess: async (shift) => {
      queryClient.setQueryData<CashShiftRecord | null>(cashQueryKeys.currentShift, shift)
      notify({ title: 'Turno abierto', description: `Caja de ${shift.location_name}.`, tone: 'success' })
      handleOpenChange(false)
      await queryClient.invalidateQueries({ queryKey: cashQueryKeys.currentShift })
    },
    onError: async (error) => {
      if (isAlreadyOpen(error)) {
        const shift = error.details?.shift as CashShiftRecord | undefined
        if (shift) queryClient.setQueryData<CashShiftRecord | null>(cashQueryKeys.currentShift, shift)
        notify({ title: 'Ya tienes un turno abierto', tone: 'info' })
        handleOpenChange(false)
        await queryClient.invalidateQueries({ queryKey: cashQueryKeys.currentShift })
        await navigate(MY_SHIFT_PATH)
        return
      }
      if (isFieldError(error)) return
      notify({
        title: 'No se pudo abrir el turno',
        description: 'Revisa tu conexión e inténtalo de nuevo.',
        tone: 'danger',
      })
    },
  })

  function handleOpenChange(next: boolean) {
    if (!next) opening.reset() // an error of this attempt must not greet the next one
    onOpenChange(next)
  }

  const available = locations.data ?? []
  const defaultLocationId = defaultLocationOf(available, [selectedLocationId, userLocationId])

  return (
    <Modal
      open={open}
      onOpenChange={handleOpenChange}
      title="Abrir turno"
      description="Registra el fondo con el que empiezas la caja. Todos tus cobros quedarán ligados a este turno."
      footer={
        <>
          <Button
            variant="secondary"
            onClick={() => {
              handleOpenChange(false)
            }}
          >
            Cancelar
          </Button>
          <Button
            type="submit"
            form={FORM_ID}
            loading={opening.isPending}
            disabled={!locations.isSuccess}
          >
            Abrir turno
          </Button>
        </>
      }
    >
      {locations.isPending && (
        <p role="status" aria-busy="true">
          <Spinner /> Cargando locaciones…
        </p>
      )}
      {locations.isError && (
        <Notice icon={TriangleAlert} tone="danger">
          No se pudieron cargar las locaciones. Cierra e inténtalo de nuevo.
        </Notice>
      )}
      {locations.isSuccess && (
        <OpenShiftForm
          formId={FORM_ID}
          locations={available}
          defaultLocationId={defaultLocationId}
          onSubmit={(input) => {
            opening.mutate(input)
          }}
          serverError={opening.error}
        />
      )}
    </Modal>
  )
}
