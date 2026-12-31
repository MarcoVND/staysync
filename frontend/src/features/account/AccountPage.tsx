import { hotelSessionStore, ROLE_LABELS, useSession } from '../../shared/auth'
import { Card, CardHeader, PageHeader } from '../../shared/design-system'
import { PushNotificationsCard } from '../../shared/push'
import { ChangePasswordForm } from './ChangePasswordForm'
import styles from './AccountPage.module.css'

/** `/mi-cuenta`: who the user is, the pushes of this device and the change of their own password. Open to every hotel role. */
export function Component() {
  const session = useSession(hotelSessionStore)
  if (session === null) return null
  const { user } = session

  const details = [
    ['Nombre', user.full_name],
    ['Correo electrónico', user.email],
    ['Rol', ROLE_LABELS[user.role]],
    ['Hotel', user.hotel_name],
  ] as const

  return (
    <>
      <PageHeader title="Mi cuenta" description="Tus datos y la seguridad de tu acceso." />
      <div className={styles.sections}>
        <Card>
          <CardHeader title="Tus datos" />
          <dl className={styles.details}>
            {details.map(([label, value]) => (
              <div key={label} className={styles.detail}>
                <dt>{label}</dt>
                <dd>{value}</dd>
              </div>
            ))}
          </dl>
        </Card>
        <PushNotificationsCard />
        <ChangePasswordForm />
      </div>
    </>
  )
}
