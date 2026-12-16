import { useMutation, useQueryClient } from '@tanstack/react-query'

import { useToast } from '../../shared/design-system'
import { extraChargesQueryKeys, updateExtraCharge } from './extra-charges-api'

/** «Reactivar»: no confirmation, it only offers the charge again. Refreshes the list. */
export function useReactivateExtraCharge() {
  const queryClient = useQueryClient()
  const { notify } = useToast()

  return useMutation({
    mutationFn: (extraChargeId: number) => updateExtraCharge(extraChargeId, { is_active: true }),
    onSuccess: async () => {
      notify({ title: 'Cargo extra reactivado', tone: 'success' })
      await queryClient.invalidateQueries({ queryKey: extraChargesQueryKeys.all })
    },
    onError: () => {
      notify({
        title: 'No se pudo reactivar el cargo extra',
        description: 'Inténtalo de nuevo en unos momentos.',
        tone: 'danger',
      })
    },
  })
}
