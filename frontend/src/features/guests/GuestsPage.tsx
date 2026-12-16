import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { UsersRound } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'

import {
  EmptyState,
  FormField,
  PageHeader,
  Table,
  TextField,
  type TableColumn,
} from '../../shared/design-system'
import { useDebouncedValue } from '../../shared/hooks/use-debounced-value'
import { guestsQueryKeys, searchGuests, type Guest } from './guests-api'
import styles from './GuestsPage.module.css'

const SEARCH_DELAY_MS = 250
const NOT_PROVIDED = '—'

const COLUMNS: TableColumn<Guest>[] = [
  {
    id: 'name',
    header: 'Nombre',
    cell: (guest) => (
      <Link to={`/huespedes/${String(guest.id)}`} className={styles.nameLink}>
        {guest.full_name}
      </Link>
    ),
  },
  { id: 'phone', header: 'Teléfono', cell: (guest) => guest.phone },
  { id: 'email', header: 'Correo', cell: (guest) => guest.email ?? NOT_PROVIDED },
  { id: 'origin', header: 'Procedencia', cell: (guest) => guest.origin ?? NOT_PROVIDED },
]

/** `/huespedes`: the guest catalog of the hotel, searched while typing (ignores case and accents). */
export function Component() {
  const [text, setText] = useState('')
  const query = useDebouncedValue(text.trim(), SEARCH_DELAY_MS)

  const guests = useQuery({
    queryKey: guestsQueryKeys.search(query),
    queryFn: () => searchGuests(query),
    placeholderData: keepPreviousData,
  })

  return (
    <>
      <PageHeader
        title="Huéspedes"
        description="Consulta a los huéspedes registrados, corrige sus datos y revisa su historial."
      />
      <div className={styles.search}>
        <FormField label="Buscar huésped" help="Por nombre, teléfono o correo. No importan mayúsculas ni acentos.">
          <TextField
            type="search"
            autoComplete="off"
            value={text}
            onChange={(event) => {
              setText(event.target.value)
            }}
          />
        </FormField>
      </div>
      {guests.isError ? (
        <div role="alert">
          <EmptyState
            title="No se pudo cargar la información"
            description="Intenta de nuevo en unos momentos."
          />
        </div>
      ) : (
        <Table
          caption="Huéspedes"
          columns={COLUMNS}
          rows={guests.data ?? []}
          getRowId={(guest) => guest.id}
          isLoading={guests.isPending}
          emptyState={
            <EmptyState
              icon={UsersRound}
              title={query === '' ? 'Aún no hay huéspedes' : 'No encontramos huéspedes'}
              description={
                query === ''
                  ? 'Se registran al crear una reservación.'
                  : 'Revisa la ortografía o busca por teléfono o correo.'
              }
            />
          }
        />
      )}
    </>
  )
}
