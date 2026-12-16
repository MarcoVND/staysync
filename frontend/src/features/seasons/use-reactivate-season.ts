import { useMutation, useQueryClient } from '@tanstack/react-query'

import { useToast } from '../../shared/design-system'
import { seasonsQueryKeys, updateSeason } from './seasons-api'

/** «Reactivar»: no confirmation, it only makes the season apply again. Refreshes the list. */
export function useReactivateSeason() {
  const queryClient = useQueryClient()
  const { notify } = useToast()

  return useMutation({
    mutationFn: (seasonId: number) => updateSeason(seasonId, { is_active: true }),
    onSuccess: async (season) => {
      const overlapping = season.overlapping_seasons.map((other) => `«${other.name}»`)
      notify({
        title: 'Temporada reactivada',
        description:
          overlapping.length > 0 ? `Se traslapa con ${overlapping.join(', ')}.` : undefined,
        tone: overlapping.length > 0 ? 'warning' : 'success',
      })
      await queryClient.invalidateQueries({ queryKey: seasonsQueryKeys.all })
    },
    onError: () => {
      notify({
        title: 'No se pudo reactivar la temporada',
        description: 'Inténtalo de nuevo en unos momentos.',
        tone: 'danger',
      })
    },
  })
}
