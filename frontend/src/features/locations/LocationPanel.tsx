import { useMutation, useQueryClient } from '@tanstack/react-query'

import { Button, SidePanel, useToast } from '../../shared/design-system'
import { LocationForm } from './LocationForm'
import { isLocationFieldError } from './location-form-errors'
import {
  EMPTY_LOCATION_FORM_VALUES,
  locationToFormValues,
} from './location-form-schema'
import {
  createLocation,
  locationsQueryKeys,
  updateLocation,
  type LocationInput,
  type LocationSummary,
} from './locations-api'

const FORM_ID = 'location-form'

export const LOCATION_CREATED_MESSAGE = 'Locación creada'
export const LOCATION_UPDATED_MESSAGE = 'Cambios guardados'

export interface LocationPanelProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  /** The location to edit; `null` opens the same form empty, to create one. */
  location: LocationSummary | null
}

/** «Nueva locación» and «Editar locación»: the same form, schema and panel for both. */
export function LocationPanel({ open, onOpenChange, location }: LocationPanelProps) {
  const queryClient = useQueryClient()
  const { notify } = useToast()
  const isEditing = location !== null

  const save = useMutation({
    mutationFn: (input: LocationInput) =>
      isEditing ? updateLocation(location.id, input) : createLocation(input),
    onSuccess: async () => {
      notify({
        title: isEditing ? LOCATION_UPDATED_MESSAGE : LOCATION_CREATED_MESSAGE,
        tone: 'success',
      })
      onOpenChange(false)
      await queryClient.invalidateQueries({ queryKey: locationsQueryKeys.all })
    },
    onError: (error) => {
      if (isLocationFieldError(error)) return
      notify({
        title: isEditing ? 'No se pudieron guardar los cambios' : 'No se pudo crear la locación',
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
      title={isEditing ? 'Editar locación' : 'Nueva locación'}
      description={
        isEditing
          ? 'El nombre no puede repetirse dentro del hotel.'
          : 'Una sede del hotel donde hay habitaciones y personal.'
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
            {isEditing ? 'Guardar cambios' : 'Crear locación'}
          </Button>
        </>
      }
    >
      <LocationForm
        // A fresh form (and fresh errors) for each location opened, and for each new one.
        key={location?.id ?? 'new'}
        formId={FORM_ID}
        initialValues={location ? locationToFormValues(location) : EMPTY_LOCATION_FORM_VALUES}
        onSubmit={(input) => {
          save.mutate(input)
        }}
        serverError={save.error}
      />
    </SidePanel>
  )
}
