import { useMutation, useQueryClient } from '@tanstack/react-query'

import { Button, SidePanel, useToast } from '../../shared/design-system'
import { RoomTypeForm } from './RoomTypeForm'
import { isRoomTypeFieldError } from './room-type-form-errors'
import { EMPTY_ROOM_TYPE_FORM_VALUES, roomTypeToFormValues } from './room-type-form-schema'
import {
  createRoomType,
  roomTypesQueryKeys,
  updateRoomType,
  type RoomTypeInput,
  type RoomTypeSummary,
} from './room-types-api'

const FORM_ID = 'room-type-form'

export const ROOM_TYPE_CREATED_MESSAGE = 'Tipo de habitación creado'
export const ROOM_TYPE_UPDATED_MESSAGE = 'Cambios guardados'

export interface RoomTypePanelProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  /** The type to edit; `null` opens the same form with the defaults, to create one. */
  roomType: RoomTypeSummary | null
}

/** «Nuevo tipo» and «Editar tipo»: the same form, schema and panel for both. */
export function RoomTypePanel({ open, onOpenChange, roomType }: RoomTypePanelProps) {
  const queryClient = useQueryClient()
  const { notify } = useToast()
  const isEditing = roomType !== null

  const save = useMutation({
    mutationFn: (input: RoomTypeInput) =>
      isEditing ? updateRoomType(roomType.id, input) : createRoomType(input),
    onSuccess: async () => {
      notify({
        title: isEditing ? ROOM_TYPE_UPDATED_MESSAGE : ROOM_TYPE_CREATED_MESSAGE,
        tone: 'success',
      })
      onOpenChange(false)
      await queryClient.invalidateQueries({ queryKey: roomTypesQueryKeys.all })
    },
    onError: (error) => {
      if (isRoomTypeFieldError(error)) return
      notify({
        title: isEditing
          ? 'No se pudieron guardar los cambios'
          : 'No se pudo crear el tipo de habitación',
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
      title={isEditing ? 'Editar tipo de habitación' : 'Nuevo tipo de habitación'}
      description={
        isEditing
          ? 'Los cambios de precio aplican a las reservaciones nuevas.'
          : 'Define la capacidad y las tarifas que comparten sus habitaciones.'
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
            {isEditing ? 'Guardar cambios' : 'Crear tipo'}
          </Button>
        </>
      }
    >
      <RoomTypeForm
        // A fresh form (and fresh errors) for each type opened, and for each new one.
        key={roomType?.id ?? 'new'}
        formId={FORM_ID}
        initialValues={roomType ? roomTypeToFormValues(roomType) : EMPTY_ROOM_TYPE_FORM_VALUES}
        onSubmit={(input) => {
          save.mutate(input)
        }}
        serverError={save.error}
      />
    </SidePanel>
  )
}
