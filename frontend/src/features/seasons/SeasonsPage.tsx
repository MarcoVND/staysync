import { useQuery } from '@tanstack/react-query'
import { CalendarRange, Info, PackageMinus, Pencil, Plus, Power, TriangleAlert } from 'lucide-react'
import { useState } from 'react'

import { hotelSessionStore, useSession } from '../../shared/auth'
import {
  Button,
  FormField,
  IconButton,
  PageHeader,
  PageState,
  Select,
  StatusBadge,
  Table,
  type SelectOption,
  type TableColumn,
} from '../../shared/design-system'
import { formatCalendarDate } from '../../shared/format'
import { Notice } from '../../shared/standalone'
import { fetchRoomTypeCatalog, roomTypesQueryKeys } from '../room-types/room-types-api'
import { ConfigBreadcrumb } from '../settings/ConfigBreadcrumb'
import { DeactivateSeasonDialog } from './DeactivateSeasonDialog'
import { SeasonPanel } from './SeasonPanel'
import { SeasonTimeline } from './SeasonTimeline'
import { currentYearIn } from './season-timeline'
import { fetchSeasons, seasonsQueryKeys, type Season } from './seasons-api'
import { useReactivateSeason } from './use-reactivate-season'
import styles from './SeasonsPage.module.css'

type StatusFilter = '' | 'active' | 'inactive'

const STATUS_FILTER_OPTIONS: readonly SelectOption[] = [
  { value: '', label: 'Todas' },
  { value: 'active', label: 'Activas' },
  { value: 'inactive', label: 'Inactivas' },
]

export const CHANGES_SCOPE_MESSAGE = 'Los cambios aplican solo a reservaciones nuevas'

/** Each pair of overlapping seasons once, as «A» with «B». */
function overlappingPairs(seasons: readonly Season[]): [Season, Season][] {
  const byId = new Map(seasons.map((season) => [season.id, season]))
  return seasons.flatMap((season) =>
    season.overlapping_seasons
      .filter((other) => other.id > season.id)
      .flatMap((other) => {
        const found = byId.get(other.id)
        return found ? [[season, found] as [Season, Season]] : []
      }),
  )
}

function ratesLabel(season: Season, activeTypesCount: number): string {
  if (season.rates.length === 0) return 'Precio base en todos'
  return `${season.rates.length} de ${Math.max(activeTypesCount, season.rates.length)} tipos`
}

/** `/config/temporadas`: seasonal rates: the list, the timeline of the year and the form. */
export function Component() {
  const session = useSession(hotelSessionStore)
  const timeZone = session?.user.hotel_timezone ?? 'America/Mexico_City'
  const currentYear = currentYearIn(timeZone)
  const [year, setYear] = useState(currentYear)
  const [statusFilter, setStatusFilter] = useState<StatusFilter>('')
  const [isPanelOpen, setIsPanelOpen] = useState(false)
  // Kept after the panel closes, so its title does not flip to «Nueva temporada» while it slides out.
  const [seasonInPanel, setSeasonInPanel] = useState<Season | null>(null)
  const [seasonToDeactivate, setSeasonToDeactivate] = useState<Season | null>(null)
  const reactivation = useReactivateSeason()

  const seasons = useQuery({ queryKey: seasonsQueryKeys.catalog, queryFn: fetchSeasons })
  const roomTypes = useQuery({ queryKey: roomTypesQueryKeys.catalog, queryFn: fetchRoomTypeCatalog })

  const activeTypes = (roomTypes.data ?? []).filter((roomType) => roomType.is_active)
  const allSeasons = seasons.data ?? []
  const visibleSeasons = allSeasons.filter((season) =>
    statusFilter === '' ? true : season.is_active === (statusFilter === 'active'),
  )
  const overlaps = overlappingPairs(allSeasons)
  const isReactivating = (season: Season) =>
    reactivation.isPending && reactivation.variables === season.id

  function openPanel(season: Season | null) {
    setSeasonInPanel(season)
    setIsPanelOpen(true)
  }

  const columns: TableColumn<Season>[] = [
    {
      id: 'name',
      header: 'Nombre',
      cell: (season) => <span className={styles.name}>{season.name}</span>,
    },
    {
      id: 'dates',
      header: 'Fechas',
      cell: (season) => (
        <span className={styles.dates}>
          {formatCalendarDate(season.start_date)} – {formatCalendarDate(season.end_date)}
        </span>
      ),
    },
    { id: 'priority', header: 'Prioridad', align: 'end', cell: (season) => season.priority },
    {
      id: 'rates',
      header: 'Precios',
      cell: (season) => ratesLabel(season, activeTypes.length),
    },
    {
      id: 'status',
      header: 'Estado',
      cell: (season) => (
        <StatusBadge kind="season" status={season.is_active ? 'active' : 'inactive'} />
      ),
    },
    {
      // Icon buttons keep the column narrow enough for 1280 px; each carries its full accessible name.
      id: 'actions',
      header: 'Acciones',
      cell: (season) => (
        <div className={styles.actions}>
          <IconButton
            icon={Pencil}
            label={`Editar ${season.name}`}
            title="Editar"
            onClick={() => {
              openPanel(season)
            }}
          />
          {season.is_active ? (
            <IconButton
              icon={PackageMinus}
              label={`Desactivar ${season.name}`}
              title="Desactivar"
              onClick={() => {
                setSeasonToDeactivate(season)
              }}
            />
          ) : (
            <IconButton
              requiresConnection
              icon={Power}
              label={`Reactivar ${season.name}`}
              title="Reactivar"
              disabled={isReactivating(season)}
              aria-busy={isReactivating(season)}
              onClick={() => {
                reactivation.mutate(season.id)
              }}
            />
          )}
        </div>
      ),
    },
  ]

  return (
    <>
      <ConfigBreadcrumb current="Temporadas" />
      <PageHeader
        title="Temporadas"
        description="Precio por noche de cada tipo de habitación en un rango de fechas. Fuera de una temporada se cobra el precio base del tipo."
        actions={
          <Button
            icon={Plus}
            onClick={() => {
              openPanel(null)
            }}
          >
            Nueva temporada
          </Button>
        }
      />
      <p className={styles.scopeNote}>
        <Info size={18} aria-hidden="true" />
        <span>{CHANGES_SCOPE_MESSAGE}. Las reservaciones ya hechas conservan su precio.</span>
      </p>
      <PageState
        isLoading={seasons.isPending || roomTypes.isPending}
        isError={seasons.isError || roomTypes.isError}
        onRetry={() => {
          void seasons.refetch()
          void roomTypes.refetch()
        }}
        isEmpty={allSeasons.length === 0}
        empty={{
          icon: CalendarRange,
          title: 'Aún no hay temporadas',
          description: 'Sin temporadas, todas las noches se cobran al precio base de cada tipo.',
          action: (
            <Button
              icon={Plus}
              onClick={() => {
                openPanel(null)
              }}
            >
              Nueva temporada
            </Button>
          ),
        }}
      >
        {overlaps.length > 0 && (
          <div className={styles.warning}>
            <Notice
              icon={TriangleAlert}
              role="status"
              title="Hay temporadas que se traslapan"
            >
              <p>Se guardaron igual. En las noches compartidas se aplica la de mayor prioridad.</p>
              <ul className={styles.warningList}>
                {overlaps.map(([first, second]) => (
                  <li key={`${first.id}-${second.id}`}>
                    «{first.name}» ({formatCalendarDate(first.start_date)} –{' '}
                    {formatCalendarDate(first.end_date)}) con «{second.name}» (
                    {formatCalendarDate(second.start_date)} – {formatCalendarDate(second.end_date)})
                  </li>
                ))}
              </ul>
            </Notice>
          </div>
        )}
        <SeasonTimeline
          seasons={allSeasons}
          year={year}
          onYearChange={setYear}
          currentYear={currentYear}
        />
        <div className={styles.filters}>
          <div className={styles.filter}>
            <FormField label="Estado">
              <Select
                options={STATUS_FILTER_OPTIONS}
                value={statusFilter}
                onChange={(event) => {
                  setStatusFilter(event.target.value as StatusFilter)
                }}
              />
            </FormField>
          </div>
        </div>
        <Table
          caption="Temporadas del hotel"
          columns={columns}
          rows={visibleSeasons}
          getRowId={(season) => season.id}
          rowClassName={(season) => (season.is_active ? undefined : styles.inactiveRow)}
          emptyState={<p>Ninguna temporada coincide con el filtro.</p>}
        />
      </PageState>
      <SeasonPanel
        open={isPanelOpen}
        onOpenChange={setIsPanelOpen}
        season={seasonInPanel}
        roomTypes={activeTypes}
      />
      <DeactivateSeasonDialog
        season={seasonToDeactivate}
        onClose={() => {
          setSeasonToDeactivate(null)
        }}
      />
    </>
  )
}
