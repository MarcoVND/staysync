import { useMutation, useQueryClient } from '@tanstack/react-query'

import { Button, SidePanel, useToast, type SelectOption } from '../../shared/design-system'
import { HoldingReservationsNotice } from './HoldingReservationsNotice'
import { RoomForm } from './RoomForm'
import { holdingReservationsOf, isRoomFieldError } from './room-form-errors'
import { EMPTY_ROOM_FORM_VALUES, roomToFormValues } from './room-form-schema'
import {
  createRoom,
  roomsQueryKeys,
  updateRoom,
  type RoomInput,
  type RoomSummary,
} from './rooms-api'

const FORM_ID = 'room-form'

export const ROOM_CREATED_MESSAGE = 'Habitación creada'
export const ROOM_UPDATED_MESSAGE = 'Cambios guardados'

export interface RoomPanelProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  /** The room to edit; `null` opens the same form with the defaults, to create one. */
  room: RoomSummary | null
  /** The options for the room in the panel: the page builds them from the catalogs. */
  locationOptions: readonly SelectOption[]
  roomTypeOptions: readonly SelectOption[]
}

/** «Nueva habitación» and «Editar habitación»: the same form, schema and panel for both. */
export function RoomPanel({
  open,
  onOpenChange,
  room,
  locationOptions,
  roomTypeOptions,
}: RoomPanelProps) {
  const queryClient = useQueryClient()
  const { notify } = useToast()
  const isEditing = room !== null

  const save = useMutation({
    mutationFn: (input: RoomInput) => (isEditing ? updateRoom(room.id, input) : createRoom(input)),
    onSuccess: async () => {
      notify({ title: isEditing ? ROOM_UPDATED_MESSAGE : ROOM_CREATED_MESSAGE, tone: 'success' })
      onOpenChange(false)
      await queryClient.invalidateQueries({ queryKey: roomsQueryKeys.all })
    },
    onError: (error) => {
      // A field error is next to its field; the 409 of a held room is listed inside the panel.
      if (isRoomFieldError(error) || holdingReservationsOf(error)) return
      notify({
        title: isEditing ? 'No se pudieron guardar los cambios' : 'No se pudo crear la habitación',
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
      title={isEditing ? 'Editar habitación' : 'Nueva habitación'}
      description={
        isEditing
          ? 'Cambiar la locación o el tipo no es posible mientras tenga reservaciones futuras activas.'
          : 'Nace disponible y activa. Su estado cambia con la operación del hotel.'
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
            {isEditing ? 'Guardar cambios' : 'Crear habitación'}
          </Button>
        </>
      }
    >
      <RoomForm
        // A fresh form (and fresh errors) for each room opened, and for each new one.
        key={room?.id ?? 'new'}
        formId={FORM_ID}
        initialValues={room ? roomToFormValues(room) : EMPTY_ROOM_FORM_VALUES}
        locationOptions={locationOptions}
        roomTypeOptions={roomTypeOptions}
        status={room?.status}
        onSubmit={(input) => {
          save.mutate(input)
        }}
        serverError={save.error}
      />
      <HoldingReservationsNotice error={save.error} />
    </SidePanel>
  )
}
