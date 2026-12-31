import { BellOff, CheckCheck } from 'lucide-react'
import { useSearchParams } from 'react-router'

import { Button, PageHeader, PageState, Pagination } from '../../shared/design-system'
import { PushNotificationsCard } from '../../shared/push'
import { NotificationList } from './NotificationList'
import {
  DEFAULT_PAGE_SIZE,
  PAGE_SIZE_OPTIONS,
  useMarkAllNotificationsRead,
  useNotifications,
} from './use-notifications'
import styles from './Notifications.module.css'

const PAGE_KEY = 'pagina'
const PAGE_SIZE_KEY = 'por-pagina'

/** `/notificaciones`: the notices of the user and the pushes of this device (HU-46). Open to the three roles. */
export function Component() {
  const [searchParams, setSearchParams] = useSearchParams()
  const { page, pageSize } = pageFrom(searchParams)
  const notifications = useNotifications(page, pageSize)
  const markAllRead = useMarkAllNotificationsRead()

  return (
    <>
      <PageHeader
        title="Notificaciones"
        description="Avisos para ti."
        actions={
          (notifications.data?.unread_count ?? 0) > 0 && (
            <Button
              variant="secondary"
              size="lg"
              icon={CheckCheck}
              requiresConnection
              loading={markAllRead.isPending}
              onClick={() => {
                markAllRead.mutate()
              }}
            >
              Marcar todas como leídas
            </Button>
          )
        }
      />
      <div className={styles.page}>
        <PushNotificationsCard />
        <PageState
          isLoading={notifications.isPending}
          isError={notifications.isError && notifications.data === undefined}
          errorMessage="No pudimos cargar tus notificaciones. Inténtalo de nuevo."
          onRetry={() => void notifications.refetch()}
          isEmpty={notifications.data?.total === 0}
          empty={{
            icon: BellOff,
            title: 'Sin notificaciones',
            description: 'Cuando haya avisos para ti, los verás aquí.',
          }}
        >
          <NotificationList notifications={notifications.data?.items ?? []} />
          <Pagination
            page={page}
            pageSize={pageSize}
            totalRows={notifications.data?.total ?? 0}
            pageSizeOptions={PAGE_SIZE_OPTIONS}
            onPageChange={(next) => {
              setSearchParams(searchFrom(next, pageSize))
            }}
            onPageSizeChange={(next) => {
              setSearchParams(searchFrom(1, next))
            }}
          />
        </PageState>
      </div>
    </>
  )
}

/** Anything invalid in the URL falls back to the default. */
function pageFrom(search: URLSearchParams): { page: number; pageSize: number } {
  const page = Number(search.get(PAGE_KEY))
  const pageSize = Number(search.get(PAGE_SIZE_KEY))
  return {
    page: Number.isInteger(page) && page > 0 ? page : 1,
    pageSize: PAGE_SIZE_OPTIONS.find((option) => option === pageSize) ?? DEFAULT_PAGE_SIZE,
  }
}

function searchFrom(page: number, pageSize: number): URLSearchParams {
  const search = new URLSearchParams()
  if (page > 1) search.set(PAGE_KEY, String(page))
  if (pageSize !== DEFAULT_PAGE_SIZE) search.set(PAGE_SIZE_KEY, String(pageSize))
  return search
}
