import { BellOff } from 'lucide-react'

import { ButtonLink, PageState, SidePanel } from '../../shared/design-system'
import { NotificationList } from './NotificationList'
import { useLatestNotifications } from './use-notifications'

export interface NotificationsPanelProps {
  open: boolean
  onOpenChange: (open: boolean) => void
}

/** What the bell of the top bar opens: the latest notices and the way to all of them. */
export function NotificationsPanel({ open, onOpenChange }: NotificationsPanelProps) {
  const notifications = useLatestNotifications()
  const close = () => {
    onOpenChange(false)
  }

  return (
    <SidePanel
      open={open}
      onOpenChange={onOpenChange}
      title="Notificaciones"
      footer={
        <ButtonLink to="/notificaciones" variant="secondary" onClick={close}>
          Ver todas
        </ButtonLink>
      }
    >
      <PageState
        isLoading={notifications.isPending}
        isError={notifications.isError && !notifications.data}
        errorMessage="No pudimos cargar tus notificaciones. Inténtalo de nuevo."
        onRetry={() => void notifications.refetch()}
        isEmpty={!notifications.data?.items.length}
        empty={{
          icon: BellOff,
          title: 'Sin notificaciones',
          description: 'Cuando haya avisos para ti, los verás aquí.',
        }}
      >
        <NotificationList notifications={notifications.data?.items ?? []} onOpen={close} />
      </PageState>
    </SidePanel>
  )
}
