import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'

import { hotelSessionStore, useSession } from '../../shared/auth'
import { Button, PageHeader, PageState, type SelectOption } from '../../shared/design-system'
import { fetchActiveLocations } from '../availability/availability-api'
import { RoomBoardFilterBar } from './RoomBoardFilterBar'
import { RoomCard } from './RoomCard'
import { RoomDetailPanel } from './RoomDetailPanel'
import { RoomStatusLegend } from './RoomStatusLegend'
import { useRoomBoardFilters } from './room-board-filters'
import type { RoomBoardEntry } from './room-board-api'
import { useRoomBoard } from './use-room-board'
import styles from './RoomBoard.module.css'

interface LocationGroup {
  id: number
  name: string
  rooms: RoomBoardEntry[]
}

/** The API sends the rooms by location and code: consecutive rooms of a location form one group. */
function groupByLocation(rooms: readonly RoomBoardEntry[]): LocationGroup[] {
  const groups = new Map<number, LocationGroup>()
  for (const room of rooms) {
    const group = groups.get(room.location.id) ?? {
      id: room.location.id,
      name: room.location.name,
      rooms: [],
    }
    group.rooms.push(room)
    groups.set(room.location.id, group)
  }
  return [...groups.values()]
}

/**
 * `/habitaciones`: the status of every room at a glance (HU-24), grouped by location, with filters by
 * location and status (kept in the URL), a legend of the colors and a side panel per room. It updates
 * by itself when the cleaning staff or a check-in/out changes a room (`useRoomBoard`).
 */
export function Component() {
  const session = useSession(hotelSessionStore)
  const { filters, hasFilters, setLocation, setStatus, clear } = useRoomBoardFilters()
  const board = useRoomBoard(filters)
  const locations = useQuery({
    queryKey: ['locations', 'active'],
    queryFn: fetchActiveLocations,
  })
  const [openRoomId, setOpenRoomId] = useState<number | null>(null)

  // The cleaning staff only sees the location they work in: do not offer the others.
  const ownLocationId = session?.user.role === 'housekeeping' ? session.user.location_id : null
  const locationOptions: SelectOption[] = [
    ...(ownLocationId === null ? [{ value: '', label: 'Todas las locaciones' }] : []),
    ...(locations.data ?? [])
      .filter((location) => ownLocationId === null || location.id === ownLocationId)
      .map((location) => ({
        value: String(location.id),
        label: location.name,
      })),
  ]

  const rooms = board.data ?? []
  const openRoom = rooms.find((room) => room.id === openRoomId) ?? null

  return (
    <>
      <PageHeader
        title="Habitaciones"
        description="El estado de cada habitación, para saber cuáles puedes entregar."
      />
      <div className={styles.toolbar}>
        <RoomBoardFilterBar
          filters={filters}
          locationOptions={locationOptions}
          onLocationChange={setLocation}
          onStatusChange={setStatus}
        />
        <RoomStatusLegend />
      </div>
      <PageState
        isLoading={board.isPending}
        // A failed refresh keeps showing the last data it has.
        isError={board.isError && board.data === undefined}
        errorMessage="No pudimos cargar el estado de las habitaciones. Inténtalo de nuevo."
        onRetry={() => void board.refetch()}
        isEmpty={rooms.length === 0}
        empty={
          hasFilters
            ? {
                title: 'Ninguna habitación coincide con los filtros',
                description: 'Prueba con otra locación u otro estado.',
                action: <Button onClick={clear}>Quitar filtros</Button>,
              }
            : {
                title: 'Aún no hay habitaciones registradas',
                description: 'Cuando el gerente registre habitaciones aparecerán aquí.',
              }
        }
      >
        <div className={styles.groups}>
          {groupByLocation(rooms).map((group) => (
            <section key={group.id} aria-labelledby={`location-${String(group.id)}`}>
              <h2 id={`location-${String(group.id)}`} className={styles.groupTitle}>
                {group.name}
                <span className={styles.groupCount}>{group.rooms.length}</span>
              </h2>
              <ul className={styles.cards}>
                {group.rooms.map((room) => (
                  <li key={room.id}>
                    <RoomCard room={room} onOpen={setOpenRoomId} />
                  </li>
                ))}
              </ul>
            </section>
          ))}
        </div>
      </PageState>
      <RoomDetailPanel
        room={openRoom}
        onClose={() => {
          setOpenRoomId(null)
        }}
      />
    </>
  )
}
