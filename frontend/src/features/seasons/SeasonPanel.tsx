import { useMutation, useQueryClient } from '@tanstack/react-query'

import { Button, SidePanel, useToast } from '../../shared/design-system'
import type { RoomTypeSummary } from '../room-types/room-types-api'
import { SeasonForm } from './SeasonForm'
import { isSeasonFieldError } from './season-form-errors'
import { emptySeasonFormValues, seasonToFormValues } from './season-form-schema'
import {
  createSeason,
  seasonsQueryKeys,
  updateSeason,
  type Season,
  type SeasonInput,
} from './seasons-api'

const FORM_ID = 'season-form'

export const SEASON_CREATED_MESSAGE = 'Temporada creada'
export const SEASON_UPDATED_MESSAGE = 'Cambios guardados'

export interface SeasonPanelProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  /** The season to edit; `null` opens the same form with the defaults, to create one. */
  season: Season | null
  /** The active room types of the hotel, with the base price shown as a reference. */
  roomTypes: readonly RoomTypeSummary[]
}

/** «Nueva temporada» and «Editar temporada»: the same form, schema and panel for both. */
export function SeasonPanel({ open, onOpenChange, season, roomTypes }: SeasonPanelProps) {
  const queryClient = useQueryClient()
  const { notify } = useToast()
  const isEditing = season !== null
  const activeIds = roomTypes.map((roomType) => roomType.id)

  const save = useMutation({
    mutationFn: (input: SeasonInput) =>
      isEditing ? updateSeason(season.id, input) : createSeason(input),
    onSuccess: async (saved) => {
      const overlapping = saved.overlapping_seasons.map((other) => `«${other.name}»`)
      notify({
        title: isEditing ? SEASON_UPDATED_MESSAGE : SEASON_CREATED_MESSAGE,
        // A warning, not an error: the season is saved and the toast says what it crosses.
        description:
          overlapping.length > 0 ? `Se traslapa con ${overlapping.join(', ')}.` : undefined,
        tone: overlapping.length > 0 ? 'warning' : 'success',
      })
      onOpenChange(false)
      await queryClient.invalidateQueries({ queryKey: seasonsQueryKeys.all })
    },
    onError: (error) => {
      if (isSeasonFieldError(error, activeIds)) return
      notify({
        title: isEditing ? 'No se pudieron guardar los cambios' : 'No se pudo crear la temporada',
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
      title={isEditing ? 'Editar temporada' : 'Nueva temporada'}
      description="Los cambios aplican solo a reservaciones nuevas."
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
            {isEditing ? 'Guardar cambios' : 'Crear temporada'}
          </Button>
        </>
      }
    >
      <SeasonForm
        // A fresh form (and fresh errors) for each season opened, and for each new one.
        key={season?.id ?? 'new'}
        formId={FORM_ID}
        initialValues={season ? seasonToFormValues(season, activeIds) : emptySeasonFormValues(activeIds)}
        roomTypes={roomTypes}
        keptRates={season ? season.rates.filter((rate) => !activeIds.includes(rate.room_type_id)) : []}
        onSubmit={(input) => {
          save.mutate(input)
        }}
        serverError={save.error}
      />
    </SidePanel>
  )
}
