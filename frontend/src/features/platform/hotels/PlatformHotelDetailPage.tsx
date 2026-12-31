import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, Building2, Pencil, Send, UserPlus } from 'lucide-react'
import { useState } from 'react'
import { Link, useParams } from 'react-router'

import { ApiError } from '../../../shared/api'
import { panelCan, panelSessionStore, useSession } from '../../../shared/auth'
import {
  Button,
  Card,
  CardHeader,
  PageHeader,
  PageState,
  StatusBadge,
  type UserStatus,
  useToast,
} from '../../../shared/design-system'
import { formatDate, formatDateTime } from '../../../shared/format'
import { EditHotelPanel } from './EditHotelPanel'
import { HotelStatusDialog } from './HotelStatusDialog'
import { InviteManagerDialog } from './InviteManagerDialog'
import { STATUS_ACTION_COPY, statusActions } from './hotel-lifecycle'
import { NO_CONTACT, PANEL_TIME_ZONE } from './hotel-format'
import { actionLabel, AUTOMATIC_ACTOR, changeLines } from './hotel-history'
import {
  fetchPlatformHotel,
  resendPlatformManagerInvitation,
  platformHotelsQueryKeys,
  type HotelManager,
  type HotelStatusAction,
  type PlatformHotelDetail,
} from './hotels-api'
import styles from './PlatformHotels.module.css'

const HOTELS_PATH = '/admin/hoteles'
const NEVER_LOGGED_IN = 'Aún no entra'

function managerStatus(manager: HotelManager): UserStatus {
  if (!manager.is_active) return 'inactive'
  return manager.has_password ? 'active' : 'pending_activation'
}

/** `/admin/hoteles/:id`: the hotel, its managers and its platform log. Never reservations, guests or payments. */
export function Component() {
  const params = useParams()
  const hotelId = Number(params.id)
  const session = useSession(panelSessionStore)
  const canEdit = session !== null && panelCan(session.user.role, 'hotel_lifecycle')
  const [isEditing, setIsEditing] = useState(false)
  const [statusAction, setStatusAction] = useState<HotelStatusAction | null>(null)

  const hotel = useQuery({
    queryKey: platformHotelsQueryKeys.detail(hotelId),
    queryFn: () => fetchPlatformHotel(hotelId),
    enabled: Number.isInteger(hotelId),
    // A 4xx answer will not change by asking again; a failed connection might.
    retry: (failures, error) => !(error instanceof ApiError && error.status < 500) && failures < 2,
  })
  const notFound = hotel.error instanceof ApiError && hotel.error.status === 404
  const detail = hotel.data

  return (
    <>
      <Link to={HOTELS_PATH} className={styles.back}>
        <ArrowLeft size={16} aria-hidden="true" />
        Volver a hoteles
      </Link>
      <PageState
        isLoading={hotel.isLoading}
        isError={hotel.isError && !notFound}
        onRetry={() => {
          void hotel.refetch()
        }}
        isEmpty={notFound || !Number.isInteger(hotelId)}
        empty={{
          icon: Building2,
          title: 'No encontramos este hotel',
          description: 'Regresa a la lista para elegir otro.',
        }}
      >
        {detail && (
          <>
            <PageHeader
              title={detail.name}
              description={detail.slug}
              actions={
                <>
                  <StatusBadge kind="hotel" status={detail.status} />
                  {canEdit && (
                    <Button
                      variant="secondary"
                      icon={Pencil}
                      onClick={() => {
                        setIsEditing(true)
                      }}
                    >
                      Editar
                    </Button>
                  )}
                </>
              }
            />
            <div className={styles.sections}>
              <HotelData hotel={detail} />
              {canEdit && <ServiceStatus hotel={detail} onAction={setStatusAction} />}
              <Managers
                hotel={detail}
                canResend={session !== null && panelCan(session.user.role, 'manager_invitations')}
                canInvite={canEdit}
              />
              <History hotel={detail} />
            </div>
            {canEdit && <EditHotelPanel hotel={detail} open={isEditing} onOpenChange={setIsEditing} />}
            {canEdit && (
              <HotelStatusDialog
                hotel={detail}
                action={statusAction}
                onClose={() => {
                  setStatusAction(null)
                }}
              />
            )}
          </>
        )}
      </PageState>
    </>
  )
}

const SERVICE_TEXT: Record<PlatformHotelDetail['status'], string> = {
  trial: 'En prueba: el personal del hotel entra y opera con normalidad.',
  active: 'Activo: el personal del hotel entra y opera con normalidad.',
  suspended:
    'Suspendido: nadie del hotel puede entrar, no se envían correos ni corren tareas. Sus datos se conservan.',
  cancelled: 'Cancelado: el hotel dejó de operar y no se puede reactivar. Sus datos se conservan.',
}

/** The valid status changes for the current status (super admin only). */
function ServiceStatus({
  hotel,
  onAction,
}: {
  hotel: PlatformHotelDetail
  onAction: (action: HotelStatusAction) => void
}) {
  const actions = statusActions(hotel.status)
  return (
    <Card>
      <CardHeader title="Estado del servicio" description={SERVICE_TEXT[hotel.status]} />
      {actions.length > 0 && (
        <div className={styles.statusActions}>
          {actions.map((action) => (
            <Button
              key={action}
              variant={STATUS_ACTION_COPY[action].variant}
              onClick={() => {
                onAction(action)
              }}
            >
              {STATUS_ACTION_COPY[action].label}
            </Button>
          ))}
        </div>
      )}
    </Card>
  )
}

function HotelData({ hotel }: { hotel: PlatformHotelDetail }) {
  const rows: [string, string][] = [
    ['Identificador', hotel.slug],
    ['Alta', formatDate(hotel.created_at, PANEL_TIME_ZONE)],
    ['Correo de contacto', hotel.contact_email ?? NO_CONTACT],
    ['Teléfono de contacto', hotel.contact_phone ?? NO_CONTACT],
  ]
  return (
    <Card>
      <CardHeader title="Datos del hotel" />
      <dl className={styles.details}>
        {rows.map(([label, value]) => (
          <div key={label} className={styles.detail}>
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
    </Card>
  )
}

interface ManagersProps {
  hotel: PlatformHotelDetail
  /** Support and super admin: a new link for a manager who has not defined a password. */
  canResend: boolean
  /** Super admin only: another manager for the hotel. */
  canInvite: boolean
}

function Managers({ hotel, canResend, canInvite }: ManagersProps) {
  const queryClient = useQueryClient()
  const { notify } = useToast()
  const [isInviting, setIsInviting] = useState(false)
  // A cancelled hotel no longer operates: nobody is invited to it again.
  const isOpen = hotel.status !== 'cancelled'
  const resend = useMutation({
    mutationFn: (manager: HotelManager) => resendPlatformManagerInvitation(hotel.id, manager.id),
    onSuccess: (saved, manager) => {
      notify({ title: `Invitación reenviada a ${manager.email}`, tone: 'success' })
      queryClient.setQueryData(platformHotelsQueryKeys.detail(hotel.id), saved)
    },
    onError: (error) => {
      notify({
        title: 'No se pudo reenviar la invitación',
        description:
          error instanceof ApiError && error.status < 500
            ? error.message
            : 'Revisa tu conexión e inténtalo de nuevo.',
        tone: 'danger',
      })
      void queryClient.invalidateQueries({ queryKey: platformHotelsQueryKeys.detail(hotel.id) })
    },
  })
  const { managers } = hotel

  return (
    <Card>
      <CardHeader
        title="Gerentes"
        description="Las personas a quienes contactar en el hotel."
        actions={
          canInvite &&
          isOpen && (
            <Button
              variant="secondary"
              icon={UserPlus}
              onClick={() => {
                setIsInviting(true)
              }}
            >
              Invitar gerente
            </Button>
          )
        }
      />
      {managers.length === 0 ? (
        <p className={styles.emptyText}>Este hotel aún no tiene gerentes.</p>
      ) : (
        <ul className={styles.list}>
          {managers.map((manager) => {
            const status = managerStatus(manager)
            return (
              <li key={manager.id} className={styles.listItem}>
                <div className={styles.listMain}>
                  <p className={styles.listTitle}>{manager.full_name}</p>
                  <p className={styles.listMeta}>{manager.email}</p>
                  <p className={styles.listMeta}>
                    {manager.last_login_at
                      ? `Último acceso: ${formatDateTime(manager.last_login_at, PANEL_TIME_ZONE)}`
                      : NEVER_LOGGED_IN}
                  </p>
                </div>
                <div className={styles.listAside}>
                  <StatusBadge kind="user" status={status} />
                  {canResend && isOpen && status === 'pending_activation' && (
                    <Button
                      variant="ghost"
                      icon={Send}
                      requiresConnection
                      loading={resend.isPending && resend.variables.id === manager.id}
                      disabled={resend.isPending}
                      aria-label={`Reenviar invitación a ${manager.full_name}`}
                      onClick={() => {
                        resend.mutate(manager)
                      }}
                    >
                      Reenviar invitación
                    </Button>
                  )}
                </div>
              </li>
            )
          })}
        </ul>
      )}
      {canInvite && <InviteManagerDialog hotel={hotel} open={isInviting} onOpenChange={setIsInviting} />}
    </Card>
  )
}

function History({ hotel }: { hotel: PlatformHotelDetail }) {
  return (
    <Card>
      <CardHeader
        title="Historial"
        description="Lo que el equipo de StaySync ha hecho con este hotel; se muestran los 50 movimientos más recientes."
      />
      {hotel.history.length === 0 ? (
        <p className={styles.emptyText}>Aún no hay movimientos registrados.</p>
      ) : (
        <ol className={styles.list}>
          {hotel.history.map((entry) => (
            <li key={entry.id} className={styles.listItem}>
              <div className={styles.listMain}>
                <p className={styles.listTitle}>{actionLabel(entry.action)}</p>
                <p className={styles.listMeta}>
                  {entry.actor_name ?? AUTOMATIC_ACTOR} · {formatDateTime(entry.created_at, PANEL_TIME_ZONE)}
                </p>
                {changeLines(entry).map((line) => (
                  <p key={line} className={styles.change}>
                    {line}
                  </p>
                ))}
              </div>
            </li>
          ))}
        </ol>
      )}
    </Card>
  )
}
