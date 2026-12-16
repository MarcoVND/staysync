import { useQuery } from '@tanstack/react-query'
import { MailX } from 'lucide-react'

import { ApiError } from '../../shared/api'
import { hotelSessionStore, useSession } from '../../shared/auth'
import {
  EmptyState,
  PageState,
  StatusBadge,
  Table,
  type TableColumn,
} from '../../shared/design-system'
import { formatDateTime } from '../../shared/format'
import {
  fetchReservationEmails,
  reservationEmailsQueryKey,
  SENT_EMAIL_TYPE_LABELS,
  type SentEmail,
} from './reservations-api'
import styles from './SentEmailsTab.module.css'

const DEFAULT_TIME_ZONE = 'America/Mexico_City'

export interface SentEmailsTabProps {
  reservationId: number
}

/**
 * «Correos enviados» of a reservation: every email tied to it, with its type, recipient, status and
 * date in the hotel's time zone (HU-29, RF-46). The detail of the reservation (HU-14) mounts it in its tab.
 */
export function SentEmailsTab({ reservationId }: SentEmailsTabProps) {
  const session = useSession(hotelSessionStore)
  const timeZone = session?.user.hotel_timezone ?? DEFAULT_TIME_ZONE

  const emails = useQuery({
    queryKey: reservationEmailsQueryKey(reservationId),
    queryFn: () => fetchReservationEmails(reservationId),
    // A 4xx answer will not change by asking again; a failed connection might.
    retry: (failures, error) => !(error instanceof ApiError && error.status < 500) && failures < 2,
  })

  const columns: TableColumn<SentEmail>[] = [
    { id: 'type', header: 'Tipo', cell: (email) => SENT_EMAIL_TYPE_LABELS[email.type] },
    {
      id: 'recipient',
      header: 'Destinatario',
      cell: (email) => <span className={styles.recipient}>{email.recipient_email}</span>,
    },
    { id: 'status', header: 'Estado', cell: (email) => <StatusBadge kind="email" status={email.status} /> },
    {
      id: 'date',
      header: 'Fecha',
      cell: (email) => formatDateTime(email.sent_at ?? email.created_at, timeZone),
    },
  ]

  const notFound = emails.error instanceof ApiError && emails.error.status === 404

  return (
    <PageState
      isLoading={emails.isLoading}
      isError={emails.isError && !notFound}
      onRetry={() => {
        void emails.refetch()
      }}
      errorMessage="No pudimos cargar los correos. Inténtalo de nuevo."
    >
      <Table
        caption="Correos enviados al huésped"
        columns={columns}
        rows={emails.data ?? []}
        getRowId={(email) => email.id}
        emptyState={
          <EmptyState
            icon={MailX}
            title="Sin correos"
            description="Cuando la reservación genere un correo para el huésped aparecerá aquí."
          />
        }
      />
    </PageState>
  )
}
