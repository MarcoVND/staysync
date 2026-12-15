import { useMutation, useQueryClient } from '@tanstack/react-query'

import { useToast } from '../../shared/design-system'
import { reactivateUser, usersQueryKeys } from './users-api'

/** «Reactivar»: no confirmation, it only gives the access back. Refreshes the list and the detail. */
export function useReactivateUser() {
  const queryClient = useQueryClient()
  const { notify } = useToast()

  return useMutation({
    mutationFn: reactivateUser,
    onSuccess: async () => {
      notify({
        title: 'Usuario reactivado',
        description: 'Ya puede iniciar sesión de nuevo.',
        tone: 'success',
      })
      await queryClient.invalidateQueries({ queryKey: usersQueryKeys.all })
    },
    onError: () => {
      notify({
        title: 'No se pudo reactivar al usuario',
        description: 'Inténtalo de nuevo en unos momentos.',
        tone: 'danger',
      })
    },
  })
}
