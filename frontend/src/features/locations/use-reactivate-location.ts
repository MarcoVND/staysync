import { useMutation, useQueryClient } from '@tanstack/react-query'

import { useToast } from '../../shared/design-system'
import { locationsQueryKeys, updateLocation } from './locations-api'

/** «Reactivar»: no confirmation, it only makes the location available again. Refreshes the list. */
export function useReactivateLocation() {
  const queryClient = useQueryClient()
  const { notify } = useToast()

  return useMutation({
    mutationFn: (locationId: number) => updateLocation(locationId, { is_active: true }),
    onSuccess: async () => {
      notify({ title: 'Locación reactivada', tone: 'success' })
      await queryClient.invalidateQueries({ queryKey: locationsQueryKeys.all })
    },
    onError: () => {
      notify({
        title: 'No se pudo reactivar la locación',
        description: 'Inténtalo de nuevo en unos momentos.',
        tone: 'danger',
      })
    },
  })
}
