import { useMutation, useQueryClient } from '@tanstack/react-query'

import { Button, Modal, useToast } from '../../shared/design-system'
import { seasonsQueryKeys, updateSeason, type Season } from './seasons-api'

export interface DeactivateSeasonDialogProps {
  /** The season to deactivate; `null` keeps the dialog closed. */
  season: Season | null
  onClose: () => void
}

/** Confirms «Desactivar». There is no delete: this explains why and what changes. */
export function DeactivateSeasonDialog({ season, onClose }: DeactivateSeasonDialogProps) {
  const queryClient = useQueryClient()
  const { notify } = useToast()

  const deactivation = useMutation({
    mutationFn: (seasonId: number) => updateSeason(seasonId, { is_active: false }),
    onSuccess: async () => {
      notify({
        title: 'Temporada desactivada',
        description: season ? `${season.name} ya no se aplica a las cotizaciones nuevas.` : undefined,
        tone: 'success',
      })
      handleClose()
      await queryClient.invalidateQueries({ queryKey: seasonsQueryKeys.all })
    },
    onError: () => {
      notify({
        title: 'No se pudo desactivar la temporada',
        description: 'Inténtalo de nuevo en unos momentos.',
        tone: 'danger',
      })
    },
  })

  function handleClose() {
    deactivation.reset()
    onClose()
  }

  return (
    <Modal
      open={season !== null}
      onOpenChange={(open) => {
        if (!open) handleClose()
      }}
      title="Desactivar temporada"
      description={season ? `¿Desactivar «${season.name}»? Las temporadas no se eliminan.` : undefined}
      footer={
        <>
          <Button variant="secondary" onClick={handleClose}>
            Cancelar
          </Button>
          <Button requiresConnection
            variant="danger"
            loading={deactivation.isPending}
            onClick={() => {
              if (season) deactivation.mutate(season.id)
            }}
          >
            Desactivar
          </Button>
        </>
      }
    >
      <ul>
        <li>No hay opción de eliminar: la temporada conserva su historial.</li>
        <li>Las noches de las reservaciones ya hechas conservan el precio con el que se vendieron.</li>
        <li>Las cotizaciones nuevas usarán la siguiente temporada vigente o el precio base.</li>
        <li>Puedes reactivarla cuando quieras.</li>
      </ul>
    </Modal>
  )
}
