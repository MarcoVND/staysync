import { useMutation, useQueryClient } from '@tanstack/react-query'

import { Button, SidePanel, useToast } from '../../shared/design-system'
import { ExtraChargeForm } from './ExtraChargeForm'
import { isExtraChargeFieldError } from './extra-charge-form-errors'
import {
  EMPTY_EXTRA_CHARGE_FORM_VALUES,
  extraChargeToFormValues,
} from './extra-charge-form-schema'
import {
  createExtraCharge,
  extraChargesQueryKeys,
  updateExtraCharge,
  type ExtraCharge,
  type ExtraChargeInput,
} from './extra-charges-api'

const FORM_ID = 'extra-charge-form'

export const EXTRA_CHARGE_CREATED_MESSAGE = 'Cargo extra creado'
export const EXTRA_CHARGE_UPDATED_MESSAGE = 'Cambios guardados'

export interface ExtraChargePanelProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  /** The charge to edit; `null` opens the same form with the defaults, to create one. */
  extraCharge: ExtraCharge | null
}

/** «Nuevo cargo» and «Editar cargo»: the same form, schema and panel for both. */
export function ExtraChargePanel({ open, onOpenChange, extraCharge }: ExtraChargePanelProps) {
  const queryClient = useQueryClient()
  const { notify } = useToast()
  const isEditing = extraCharge !== null

  const save = useMutation({
    mutationFn: (input: ExtraChargeInput) =>
      isEditing ? updateExtraCharge(extraCharge.id, input) : createExtraCharge(input),
    onSuccess: async () => {
      notify({
        title: isEditing ? EXTRA_CHARGE_UPDATED_MESSAGE : EXTRA_CHARGE_CREATED_MESSAGE,
        tone: 'success',
      })
      onOpenChange(false)
      await queryClient.invalidateQueries({ queryKey: extraChargesQueryKeys.all })
    },
    onError: (error) => {
      if (isExtraChargeFieldError(error)) return
      notify({
        title: isEditing ? 'No se pudieron guardar los cambios' : 'No se pudo crear el cargo extra',
        description: 'Revisa tu conexión e inténtalo de nuevo.',
        tone: 'danger',
      })
    },
  })

  function handleOpenChange(next: boolean) {
    if (!next) save.reset() // an error of this attempt must not greet the next one
    onOpenChange(next)
  }

  return (
    <SidePanel
      open={open}
      onOpenChange={handleOpenChange}
      title={isEditing ? 'Editar cargo extra' : 'Nuevo cargo extra'}
      description={
        isEditing && extraCharge.is_system
          ? 'Es un cargo del sistema: puedes cambiar su nombre y su monto, pero no desactivarlo.'
          : 'El monto es una sugerencia: se puede ajustar al aplicar el cargo.'
      }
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
          <Button type="submit" form={FORM_ID} loading={save.isPending}>
            {isEditing ? 'Guardar cambios' : 'Crear cargo'}
          </Button>
        </>
      }
    >
      <ExtraChargeForm
        // A fresh form (and fresh errors) for each charge opened, and for each new one.
        key={extraCharge?.id ?? 'new'}
        formId={FORM_ID}
        initialValues={
          extraCharge ? extraChargeToFormValues(extraCharge) : EMPTY_EXTRA_CHARGE_FORM_VALUES
        }
        onSubmit={(input) => {
          save.mutate(input)
        }}
        serverError={save.error}
      />
    </SidePanel>
  )
}
