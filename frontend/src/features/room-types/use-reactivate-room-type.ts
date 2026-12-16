import { useMutation, useQueryClient } from '@tanstack/react-query'

import { useToast } from '../../shared/design-system'
import { roomTypesQueryKeys, updateRoomType } from './room-types-api'

/** «Reactivar»: no confirmation, it only makes the type available again. Refreshes the list. */
export function useReactivateRoomType() {
  const queryClient = useQueryClient()
  const { notify } = useToast()

  return useMutation({
    mutationFn: (roomTypeId: number) => updateRoomType(roomTypeId, { is_active: true }),
    onSuccess: async () => {
      notify({ title: 'Tipo de habitación reactivado', tone: 'success' })
      await queryClient.invalidateQueries({ queryKey: roomTypesQueryKeys.all })
    },
    onError: () => {
      notify({
        title: 'No se pudo reactivar el tipo de habitación',
        description: 'Inténtalo de nuevo en unos momentos.',
        tone: 'danger',
      })
    },
  })
}
