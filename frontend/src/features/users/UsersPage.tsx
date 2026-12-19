import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { MailPlus, UserCheck, UserPlus, UserX, Users } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'

import { hotelSessionStore, ROLE_LABELS, useSession, type HotelRole } from '../../shared/auth'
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
import { formatDateTime } from '../../shared/format'
import { ConfigBreadcrumb } from '../settings/ConfigBreadcrumb'
import { DeactivateUserDialog } from './DeactivateUserDialog'
import { NewUserPanel } from './NewUserPanel'
import { ResendInvitationDialog } from './ResendInvitationDialog'
import { statusOf } from './user-status'
import { useReactivateUser } from './use-reactivate-user'
import {
  fetchUsers,
  usersQueryKeys,
  type UserListParams,
  type UserStatusFilter,
  type UserSummary,
} from './users-api'
import styles from './UsersPage.module.css'

const PAGE_SIZE_OPTIONS = [10, 25, 50] as const
const DEFAULT_PAGE_SIZE = PAGE_SIZE_OPTIONS[0]
const NO_ACCESS_YET = 'Aún no entra'
const NO_LOCATION = '—'

const ROLE_FILTER_OPTIONS: readonly SelectOption[] = [
  { value: '', label: 'Todos los roles' },
  ...(Object.keys(ROLE_LABELS) as HotelRole[]).map((role) => ({
    value: role,
    label: ROLE_LABELS[role],
  })),
]

const STATUS_FILTER_OPTIONS: readonly SelectOption[] = [
  { value: '', label: 'Todos los estados' },
  { value: 'active', label: 'Activos' },
  { value: 'inactive', label: 'Inactivos' },
  { value: 'pending', label: 'Pendientes de activar' },
]

/** `/config/usuarios`: the manager's list of users: create, open, resend, deactivate and reactivate. */
export function Component() {
  const session = useSession(hotelSessionStore)
  const timeZone = session?.user.hotel_timezone ?? 'America/Mexico_City'
  const [params, setParams] = useState<UserListParams>({
    page: 1,
    pageSize: DEFAULT_PAGE_SIZE,
    role: '',
    status: '',
  })
  const [isCreating, setIsCreating] = useState(false)
  const [userToInvite, setUserToInvite] = useState<UserSummary | null>(null)
  const [userToDeactivate, setUserToDeactivate] = useState<UserSummary | null>(null)
  const reactivation = useReactivateUser()

  const users = useQuery({
    queryKey: usersQueryKeys.list(params),
    queryFn: () => fetchUsers(params),
    placeholderData: keepPreviousData,
  })

  const isReactivating = (user: UserSummary) =>
    reactivation.isPending && reactivation.variables === user.id
  const hasFilters = params.role !== '' || params.status !== ''

  const columns: TableColumn<UserSummary>[] = [
    {
      id: 'name',
      header: 'Nombre',
      cell: (user) => (
        <Link to={`/config/usuarios/${user.id}`} className={styles.nameLink}>
          {user.full_name}
        </Link>
      ),
    },
    {
      id: 'email',
      header: 'Correo',
      cell: (user) => <EmailAddress email={user.email} />,
    },
    { id: 'role', header: 'Rol', cell: (user) => ROLE_LABELS[user.role] },
    {
      id: 'location',
      header: 'Locación',
      cell: (user) => user.location?.name ?? NO_LOCATION,
    },
    {
      id: 'status',
      header: 'Estado',
      cell: (user) => <StatusBadge kind="user" status={statusOf(user)} />,
    },
    {
      id: 'lastLogin',
      header: 'Último acceso',
      cell: (user) =>
        user.last_login_at ? formatDateTime(user.last_login_at, timeZone) : NO_ACCESS_YET,
    },
    {
      // Icon buttons keep the column narrow enough for 1280 px; each one carries its full accessible
      // name («Desactivar a Ana López») and a tooltip with the action.
      id: 'actions',
      header: 'Acciones',
      cell: (user) => (
        <div className={styles.actions}>
          {user.pending_activation && user.is_active && (
            <IconButton
              icon={MailPlus}
              label={`Reenviar invitación a ${user.full_name}`}
              title="Reenviar invitación"
              onClick={() => {
                setUserToInvite(user)
              }}
            />
          )}
          {user.id !== session?.user.id &&
            (user.is_active ? (
              <IconButton
                icon={UserX}
                label={`Desactivar a ${user.full_name}`}
                title="Desactivar"
                onClick={() => {
                  setUserToDeactivate(user)
                }}
              />
            ) : (
              <IconButton
                requiresConnection
                icon={UserCheck}
                label={`Reactivar a ${user.full_name}`}
                title="Reactivar"
                disabled={isReactivating(user)}
                aria-busy={isReactivating(user)}
                onClick={() => {
                  reactivation.mutate(user.id)
                }}
              />
            ))}
        </div>
      ),
    },
  ]

  return (
    <>
      <ConfigBreadcrumb current="Usuarios" />
      <PageHeader
        title="Usuarios"
        description="Da acceso al personal del hotel y asigna su rol."
        actions={
          <Button
            icon={UserPlus}
            onClick={() => {
              setIsCreating(true)
            }}
          >
            Nuevo usuario
          </Button>
        }
      />
      <div className={styles.filters}>
        <div className={styles.filter}>
          <FormField label="Rol">
            <Select
              options={ROLE_FILTER_OPTIONS}
              value={params.role}
              onChange={(event) => {
                setParams({
                  ...params,
                  page: 1,
                  role: event.target.value as HotelRole | '',
                })
              }}
            />
          </FormField>
        </div>
        <div className={styles.filter}>
          <FormField label="Estado">
            <Select
              options={STATUS_FILTER_OPTIONS}
              value={params.status}
              onChange={(event) => {
                setParams({
                  ...params,
                  page: 1,
                  status: event.target.value as UserStatusFilter | '',
                })
              }}
            />
          </FormField>
        </div>
      </div>
      <PageState
        isLoading={users.isPending}
        isError={users.isError}
        onRetry={() => {
          void users.refetch()
        }}
        isEmpty={users.data?.total === 0}
        empty={
          hasFilters
            ? {
                icon: Users,
                title: 'Ningún usuario coincide con los filtros',
                description: 'Cambia el rol o el estado para ver a más personas.',
              }
            : {
                icon: Users,
                title: 'Aún no hay usuarios',
                description: 'Crea el primero para darle acceso a StaySync.',
              }
        }
      >
        <Table
          caption="Usuarios del hotel"
          columns={columns}
          rows={users.data?.items ?? []}
          getRowId={(user) => user.id}
          rowClassName={(user) => (user.is_active ? undefined : styles.inactiveRow)}
          pagination={{
            page: params.page,
            pageSize: params.pageSize,
            totalRows: users.data?.total ?? 0,
            pageSizeOptions: PAGE_SIZE_OPTIONS,
            onPageChange: (page) => {
              setParams({ ...params, page })
            },
            onPageSizeChange: (pageSize) => {
              setParams({ ...params, page: 1, pageSize })
            },
          }}
        />
      </PageState>
      <NewUserPanel open={isCreating} onOpenChange={setIsCreating} />
      <DeactivateUserDialog
        user={userToDeactivate}
        onClose={() => {
          setUserToDeactivate(null)
        }}
      />
      <ResendInvitationDialog
        user={userToInvite}
        onClose={() => {
          setUserToInvite(null)
        }}
      />
    </>
  )
}

/** Lets the address break after the «@» (domain on its own line) before cutting a word. */
function EmailAddress({ email }: { email: string }) {
  const at = email.indexOf('@')
  if (at < 0) return <span className={styles.email}>{email}</span>
  return (
    <span className={styles.email}>
      {email.slice(0, at + 1)}
      <wbr />
      {email.slice(at + 1)}
    </span>
  )
}
