import { useMutation, useQueryClient } from '@tanstack/react-query'

import { ApiError } from '../../shared/api'
import { useToast } from '../../shared/design-system'
import { roomsQueryKeys, updateRoom } from './rooms-api'

/** «Reactivar»: no confirmation, it only makes the room available again. Refreshes the list. */
export function useReactivateRoom() {
  const queryClient = useQueryClient()
  const { notify } = useToast()

  return useMutation({
    mutationFn: (roomId: number) => updateRoom(roomId, { is_active: true }),
    onSuccess: async () => {
      notify({ title: 'Habitación reactivada', tone: 'success' })
      await queryClient.invalidateQueries({ queryKey: roomsQueryKeys.all })
    },
    onError: (error) => {
      notify({
        title: 'No se pudo reactivar la habitación',
        // The API refuses while its location or type is closed: its message says which.
        description:
          error instanceof ApiError && error.status === 422
            ? (error.fieldMessage('location_id') ?? error.fieldMessage('room_type_id'))
            : 'Inténtalo de nuevo en unos momentos.',
        tone: 'danger',
      })
    },
  })
}
