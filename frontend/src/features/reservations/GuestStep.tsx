import { useQuery } from '@tanstack/react-query'
import { Search, UserPlus, UserRoundCheck } from 'lucide-react'
import { useState } from 'react'

import { Button, FormField, Select, TextField } from '../../shared/design-system'
import { useDebouncedValue } from '../../shared/hooks/use-debounced-value'
import { Notice } from '../../shared/standalone'
import { GuestForm, NO_EMAIL_MESSAGE } from '../guests/GuestForm'
import { guestsQueryKeys, searchGuests, type Guest, type GuestInput } from '../guests/guests-api'
import type { ReservationDraft } from './reservation-draft'
import { SOURCE_LABELS, type ReservationSource } from './reservations-api'
import { StepHeading } from './StepHeading'
import styles from './NewReservationPage.module.css'

const SEARCH_DELAY_MS = 250
const GUEST_FORM_ID = 'wizard-guest-form'
const SOURCE_REQUIRED_MESSAGE = 'Elige cómo llegó la reservación'
const SOURCE_OPTIONS = (Object.keys(SOURCE_LABELS) as ReservationSource[]).map((source) => ({
  value: source,
  label: SOURCE_LABELS[source],
}))

export type GuestChoice =
  { kind: 'existing'; guest: Guest } | { kind: 'new'; guest: GuestInput }

export interface GuestStepProps {
  draft: ReservationDraft
  onChange: (changes: Partial<ReservationDraft>) => void
  /** The guest is chosen (or typed and valid) and so is the source: ask for the quote. */
  onNext: (choice: GuestChoice) => void
  onBack: () => void
  /** The quote is being requested. */
  isLoading: boolean
  /** A failure of the quote that is not a taken room (a connection problem, for example). */
  errorMessage: string | null
}

/** Step 2: a registered guest (searched while typing) or a new one, and how the reservation arrived. */
export function GuestStep({ draft, onChange, onNext, onBack, isLoading, errorMessage }: GuestStepProps) {
  const [searchText, setSearchText] = useState('')
  const [sourceError, setSourceError] = useState<string | undefined>()
  const query = useDebouncedValue(searchText.trim(), SEARCH_DELAY_MS)

  const results = useQuery({
    queryKey: guestsQueryKeys.search(query),
    queryFn: () => searchGuests(query),
    enabled: draft.guestMode === 'existing' && query !== '' && draft.existingGuest === null,
  })

  function checkedSource(): boolean {
    if (draft.source === '') {
      setSourceError(SOURCE_REQUIRED_MESSAGE)
      return false
    }
    setSourceError(undefined)
    return true
  }

  function continueWithExisting() {
    if (draft.existingGuest === null || !checkedSource()) return
    onNext({ kind: 'existing', guest: draft.existingGuest })
  }

  function continueWithNew(input: GuestInput) {
    if (!checkedSource()) return
    onNext({ kind: 'new', guest: input })
  }

  const isExisting = draft.guestMode === 'existing'

  return (
    <section aria-labelledby="step-title" className={styles.stepBody}>
      <div id="step-title">
        <StepHeading>Huésped y origen</StepHeading>
      </div>
      <div className={styles.modeToggle} role="group" aria-label="Tipo de huésped">
        <Button
          variant={isExisting ? 'primary' : 'secondary'}
          icon={Search}
          aria-pressed={isExisting}
          onClick={() => {
            onChange({ guestMode: 'existing' })
          }}
        >
          Huésped registrado
        </Button>
        <Button
          variant={isExisting ? 'secondary' : 'primary'}
          icon={UserPlus}
          aria-pressed={!isExisting}
          onClick={() => {
            onChange({ guestMode: 'new' })
          }}
        >
          Huésped nuevo
        </Button>
      </div>

      {isExisting ? (
        <>
          {draft.existingGuest ? (
            <SelectedGuest
              guest={draft.existingGuest}
              onChange={() => {
                onChange({ existingGuest: null })
              }}
            />
          ) : (
            <>
              <FormField
                label="Buscar huésped"
                help="Escribe el nombre, teléfono o correo. No importan mayúsculas ni acentos."
              >
                <TextField
                  type="search"
                  autoComplete="off"
                  value={searchText}
                  onChange={(event) => {
                    setSearchText(event.target.value)
                  }}
                />
              </FormField>
              <SearchResults
                query={query}
                isTyping={searchText.trim() !== query}
                isLoading={results.isFetching}
                isError={results.isError}
                guests={results.data ?? []}
                onPick={(guest) => {
                  onChange({ existingGuest: guest })
                }}
              />
            </>
          )}
        </>
      ) : (
        <GuestForm
          formId={GUEST_FORM_ID}
          initialValues={draft.newGuest}
          onValuesChange={(values) => {
            onChange({ newGuest: values })
          }}
          onSubmit={continueWithNew}
        />
      )}

      <div className={styles.sourceField}>
        <FormField label="Origen de la reservación" error={sourceError} required>
          <Select
            options={SOURCE_OPTIONS}
            placeholder="Selecciona el origen"
            value={draft.source}
            onChange={(event) => {
              setSourceError(undefined)
              onChange({ source: event.target.value as ReservationSource })
            }}
          />
        </FormField>
      </div>

      {errorMessage && (
        <Notice icon={UserRoundCheck} role="alert" tone="danger">
          {errorMessage}
        </Notice>
      )}
      <div className={styles.footer}>
        <Button variant="secondary" onClick={onBack}>
          Atrás
        </Button>
        {isExisting ? (
          <Button
            loading={isLoading}
            disabled={draft.existingGuest === null}
            onClick={continueWithExisting}
          >
            Continuar
          </Button>
        ) : (
          <Button type="submit" form={GUEST_FORM_ID} loading={isLoading}>
            Continuar
          </Button>
        )}
      </div>
    </section>
  )
}

function SelectedGuest({ guest, onChange }: { guest: Guest; onChange: () => void }) {
  return (
    <div className={styles.selectedGuest}>
      <p className={styles.guestName}>{guest.full_name}</p>
      <p className={styles.guestMeta}>{[guest.phone, guest.email, guest.origin].filter(Boolean).join(' · ')}</p>
      {guest.email === null && (
        <p className={styles.extraWarning} role="status">
          {NO_EMAIL_MESSAGE}
        </p>
      )}
      <Button variant="secondary" onClick={onChange}>
        Cambiar huésped
      </Button>
    </div>
  )
}

interface SearchResultsProps {
  query: string
  isTyping: boolean
  isLoading: boolean
  isError: boolean
  guests: readonly Guest[]
  onPick: (guest: Guest) => void
}

function SearchResults({ query, isTyping, isLoading, isError, guests, onPick }: SearchResultsProps) {
  if (query === '') {
    return <p className={styles.hint}>Escribe para buscar entre los huéspedes registrados.</p>
  }
  if (isError) {
    return (
      <p role="alert" className={styles.hint}>
        No se pudo buscar. Revisa tu conexión e inténtalo de nuevo.
      </p>
    )
  }
  if (isLoading || isTyping) {
    return (
      <p role="status" className={styles.hint}>
        Buscando…
      </p>
    )
  }
  if (guests.length === 0) {
    return (
      <p role="status" className={styles.hint}>
        No encontramos huéspedes con esa búsqueda. Puedes capturar uno nuevo.
      </p>
    )
  }
  return (
    <ul className={styles.results} aria-label="Resultados de la búsqueda">
      {guests.map((guest) => (
        <li key={guest.id}>
          <button
            type="button"
            className={styles.result}
            onClick={() => {
              onPick(guest)
            }}
          >
            <span className={styles.guestName}>{guest.full_name}</span>
            <span className={styles.guestMeta}>
              {[guest.phone, guest.email, guest.origin].filter(Boolean).join(' · ')}
            </span>
          </button>
        </li>
      ))}
    </ul>
  )
}
