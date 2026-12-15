import { Clock, Hotel } from 'lucide-react'
import { useSearchParams } from 'react-router'

import { PageHeader } from '../../shared/design-system'
import styles from './LoginPage.module.css'

const REASON_NOTICES = {
  'sesion-expirada': {
    icon: Clock,
    message: 'Tu sesión expiró',
    hint: 'Inicia sesión de nuevo para continuar.',
    suspended: false,
  },
  'hotel-suspendido': {
    icon: Hotel,
    message: 'Hotel suspendido, contacta a StaySync',
    hint: 'Mientras el hotel esté suspendido nadie puede iniciar sesión.',
    suspended: true,
  },
} as const

function noticeFor(reason: string | null) {
  return reason !== null && Object.hasOwn(REASON_NOTICES, reason)
    ? REASON_NOTICES[reason as keyof typeof REASON_NOTICES]
    : undefined
}

/** Placeholder: it only explains why the user came back. The login form is HU-01. */
export function Component() {
  const [searchParams] = useSearchParams()
  const notice = noticeFor(searchParams.get('motivo'))

  return (
    <main>
      <PageHeader title="Iniciar sesión" />
      {notice && (
        <div role="alert" className={`${styles.notice} ${notice.suspended ? styles.suspended : ''}`}>
          <notice.icon size={20} aria-hidden="true" />
          <div>
            <p className={styles.noticeTitle}>{notice.message}</p>
            <p>{notice.hint}</p>
          </div>
        </div>
      )}
    </main>
  )
}
