import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Clock, Info } from 'lucide-react'

import { ApiError } from '../../shared/api'
import { refreshHotelUser } from '../../shared/auth'
import { PageHeader, PageState, useToast } from '../../shared/design-system'
import { ConfigBreadcrumb } from '../settings/ConfigBreadcrumb'
import { PoliciesForm } from './PoliciesForm'
import {
  fetchPolicies,
  policiesQueryKeys,
  savePolicies,
  type PoliciesInput,
} from './policies-api'
import { POLICIES_FORM_FIELDS, policiesToFormValues } from './policies-form-schema'
import { lastChangeText } from './policies-text'
import styles from './PoliciesPage.module.css'

export const POLICIES_SCOPE_MESSAGE = 'Aplica a las reservaciones nuevas'
export const POLICIES_SAVED_MESSAGE = 'Políticas guardadas'

function isFieldError(error: unknown): boolean {
  return error instanceof ApiError && POLICIES_FORM_FIELDS.some((field) => error.fieldMessage(field))
}

/** `/config/politicas`: the policies of the hotel: deposit, hold time, reschedule validity, check-in/out times and time zone. */
export function Component() {
  const queryClient = useQueryClient()
  const { notify } = useToast()
  const policies = useQuery({ queryKey: policiesQueryKeys.all, queryFn: fetchPolicies })

  const save = useMutation({
    mutationFn: (input: PoliciesInput) => savePolicies(input),
    onSuccess: async (saved) => {
      queryClient.setQueryData(policiesQueryKeys.all, saved)
      notify({ title: POLICIES_SAVED_MESSAGE, description: POLICIES_SCOPE_MESSAGE, tone: 'success' })
      // The time zone of the hotel lives in the session of the user: bring it up to date now.
      await refreshHotelUser().catch(() => undefined)
    },
    onError: (error) => {
      if (isFieldError(error)) return
      notify({
        title: 'No se pudieron guardar las políticas',
        description: 'Revisa tu conexión e inténtalo de nuevo.',
        tone: 'danger',
      })
    },
  })

  return (
    <>
      <ConfigBreadcrumb current="Políticas" />
      <PageHeader
        title="Políticas"
        description="Anticipo, apartado, vigencia para reprogramar, horarios y zona horaria del hotel."
      />
      <PageState
        isLoading={policies.isPending}
        isError={policies.isError}
        onRetry={() => {
          void policies.refetch()
        }}
        isEmpty={false}
        empty={{ icon: Info, title: 'Sin políticas' }}
      >
        {policies.data && (
          <div className={styles.layout}>
            <div className={styles.notes}>
              <p className={styles.note}>
                <Info size={18} aria-hidden="true" />
                <span>{POLICIES_SCOPE_MESSAGE}. Las reservaciones ya hechas conservan su anticipo.</span>
              </p>
              <p className={styles.note}>
                <Clock size={18} aria-hidden="true" />
                <span className={styles.lastChange}>{lastChangeText(policies.data)}</span>
              </p>
            </div>
            <PoliciesForm
              // A fresh form after each save, with what the API stored.
              key={policies.data.updated_at}
              initialValues={policiesToFormValues(policies.data)}
              onSubmit={(input) => {
                save.mutate(input)
              }}
              isSaving={save.isPending}
              serverError={save.error}
            />
          </div>
        )}
      </PageState>
    </>
  )
}
