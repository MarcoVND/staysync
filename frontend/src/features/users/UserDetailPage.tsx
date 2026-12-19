import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, UserCheck, UserRoundX, UserX } from 'lucide-react'
import { useState } from 'react'
import { Link, useParams } from 'react-router'

import { ApiError } from '../../shared/api'
import { hotelSessionStore, ROLE_LABELS, useSession } from '../../shared/auth'
import {
  Button,
  Card,
  CardHeader,
  PageHeader,
  PageState,
  StatusBadge,
  useToast,
} from '../../shared/design-system'
import { formatDateTime } from '../../shared/format'
import { DeactivateUserDialog } from './DeactivateUserDialog'
import { UserForm } from './UserForm'
import { isFieldError } from './user-form-errors'
import { userToFormValues } from './user-form-schema'
import { statusOf } from './user-status'
import { useReactivateUser } from './use-reactivate-user'
import { fetchUser, updateUser, usersQueryKeys, type UserDetail } from './users-api'
import styles from './UserDetailPage.module.css'

const FORM_ID = 'edit-user-form'
const USERS_PATH = '/config/usuarios'
const OWN_ROLE_REASON = 'No puedes cambiar tu propio rol. Pídeselo a otro gerente.'
const PENDING_EMAIL_HINT = 'Si cambias el correo, enviaremos la invitación al nuevo correo.'
const NEVER_MODIFIED = 'Sin modificaciones'
const UNKNOWN_MODIFIER = 'StaySync'

export const USER_UPDATED_MESSAGE = 'Cambios guardados'

function lastModificationText(user: UserDetail, timeZone: string): string {
  if (user.last_modified_at === null) return NEVER_MODIFIED
  const who = user.last_modified_by?.full_name ?? UNKNOWN_MODIFIER
  return `Última modificación: ${who}, ${formatDateTime(user.last_modified_at, timeZone)}`
}

/** `/config/usuarios/:id`: the shared user form with the saved values, and the user's status actions. */
export function Component() {
  const params = useParams()
  const userId = Number(params.id)
  const session = useSession(hotelSessionStore)
  const timeZone = session?.user.hotel_timezone ?? 'America/Mexico_City'
  const queryClient = useQueryClient()
  const [isDeactivating, setIsDeactivating] = useState(false)
  const reactivation = useReactivateUser()
  const { notify } = useToast()

  const user = useQuery({
    queryKey: usersQueryKeys.detail(userId),
    queryFn: () => fetchUser(userId),
    enabled: Number.isInteger(userId),
    // A 4xx answer will not change by asking again; a failed connection might.
    retry: (failures, error) => !(error instanceof ApiError && error.status < 500) && failures < 2,
  })

  const edition = useMutation({
    mutationFn: (input: Parameters<typeof updateUser>[1]) => updateUser(userId, input),
    onSuccess: async (saved, input) => {
      const closedSessions = user.data !== undefined && input.role !== user.data.role
      notify({
        title: USER_UPDATED_MESSAGE,
        description: closedSessions ? 'Se cerraron sus sesiones abiertas.' : undefined,
        tone: 'success',
      })
      queryClient.setQueryData(usersQueryKeys.detail(userId), saved)
      await queryClient.invalidateQueries({ queryKey: usersQueryKeys.all })
    },
    onError: (error) => {
      if (isFieldError(error)) return
      notify({
        title: 'No se pudieron guardar los cambios',
        description: 'Revisa tu conexión e inténtalo de nuevo.',
        tone: 'danger',
      })
    },
  })

  const notFound = user.error instanceof ApiError && user.error.status === 404
  const detail = user.data
  const isOwnAccount = detail !== undefined && session?.user.id === detail.id

  return (
    <>
      <Link to={USERS_PATH} className={styles.back}>
        <ArrowLeft size={16} aria-hidden="true" />
        Volver a usuarios
      </Link>
      <PageState
        isLoading={user.isLoading}
        isError={user.isError && !notFound}
        onRetry={() => {
          void user.refetch()
        }}
        isEmpty={notFound || !Number.isInteger(userId)}
        empty={{
          icon: UserRoundX,
          title: 'No encontramos a este usuario',
          description: 'Puede que ya no exista. Regresa a la lista para elegir otro.',
        }}
      >
        {detail && (
          <>
            <PageHeader
              title={detail.full_name}
              description={ROLE_LABELS[detail.role]}
              actions={
                <>
                  <StatusBadge kind="user" status={statusOf(detail)} />
                  {!isOwnAccount &&
                    (detail.is_active ? (
                      <Button
                        variant="secondary"
                        icon={UserX}
                        onClick={() => {
                          setIsDeactivating(true)
                        }}
                      >
                        Desactivar
                      </Button>
                    ) : (
                      <Button requiresConnection
                        variant="secondary"
                        icon={UserCheck}
                        loading={reactivation.isPending}
                        onClick={() => {
                          reactivation.mutate(detail.id)
                        }}
                      >
                        Reactivar
                      </Button>
                    ))}
                </>
              }
            />
            <div className={styles.sections}>
              <Card>
                <CardHeader
                  title="Datos del usuario"
                  description={lastModificationText(detail, timeZone)}
                />
                <div className={styles.form}>
                  <UserForm
                    key={`${detail.full_name}|${detail.email}|${detail.role}|${detail.location?.id ?? ''}`}
                    formId={FORM_ID}
                    initialValues={userToFormValues(detail)}
                    onSubmit={(input) => {
                      edition.mutate(input)
                    }}
                    serverError={edition.error}
                    savedRole={detail.role}
                    roleLockedReason={isOwnAccount ? OWN_ROLE_REASON : undefined}
                    emailHelp={detail.pending_activation ? PENDING_EMAIL_HINT : undefined}
                  />
                </div>
                <div className={styles.actions}>
                  <Button type="submit" form={FORM_ID} loading={edition.isPending}>
                    Guardar cambios
                  </Button>
                </div>
              </Card>
            </div>
            <DeactivateUserDialog
              user={isDeactivating ? detail : null}
              onClose={() => {
                setIsDeactivating(false)
              }}
            />
          </>
        )}
      </PageState>
    </>
  )
}
