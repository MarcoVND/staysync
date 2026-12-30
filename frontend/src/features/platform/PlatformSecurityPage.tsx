import { ShieldAlert, ShieldCheck, TriangleAlert } from 'lucide-react'
import { useState } from 'react'

import {
  activatePanelMfa,
  PANEL_ROLE_LABELS,
  panelSessionStore,
  startPanelMfaSetup,
  useSession,
  type MfaSetupData,
} from '../../shared/auth'
import { Button, Card, CardHeader, PageHeader, useToast } from '../../shared/design-system'
import { Notice } from '../../shared/standalone'
import accountStyles from '../account/AccountPage.module.css'
import { DisableMfaDialog } from './DisableMfaDialog'
import { MfaSetupSteps } from './MfaSetupSteps'
import { platformErrorMessage } from './platform-errors'
import styles from './Platform.module.css'

function MfaSection({ enabled, mandatory }: { enabled: boolean; mandatory: boolean }) {
  const { notify } = useToast()
  const [setup, setSetup] = useState<MfaSetupData | null>(null)
  const [starting, setStarting] = useState(false)
  const [disabling, setDisabling] = useState(false)
  const [failure, setFailure] = useState<string | null>(null)

  async function start() {
    setFailure(null)
    setStarting(true)
    try {
      setSetup(await startPanelMfaSetup())
    } catch (error) {
      setFailure(
        platformErrorMessage(error, 'No pudimos generar el código QR. Inténtalo de nuevo en unos minutos.'),
      )
    } finally {
      setStarting(false)
    }
  }

  if (enabled) {
    return (
      <div className={styles.section}>
        <Notice icon={ShieldCheck} tone="success" role="status" title="Tu segundo factor está activo">
          <p>Al iniciar sesión te pedimos un código de tu app autenticadora.</p>
        </Notice>
        {mandatory ? (
          <p>Es obligatorio para un super admin, así que no se puede desactivar.</p>
        ) : (
          <Button
            variant="danger"
            onClick={() => {
              setDisabling(true)
            }}
          >
            Desactivar
          </Button>
        )}
        {disabling && (
          <DisableMfaDialog
            onClose={() => {
              setDisabling(false)
            }}
            onDisabled={() => {
              setDisabling(false)
              notify({ title: 'Segundo factor desactivado', tone: 'success' })
            }}
          />
        )}
      </div>
    )
  }

  if (setup !== null) {
    return (
      <div className={styles.section}>
        <MfaSetupSteps
          setup={setup}
          onActivate={async (code) => {
            await activatePanelMfa(code)
            setSetup(null)
            notify({ title: 'Segundo factor activado', tone: 'success' })
          }}
        />
        <Button
          variant="ghost"
          onClick={() => {
            setSetup(null)
          }}
        >
          Cancelar
        </Button>
      </div>
    )
  }

  return (
    <div className={styles.section}>
      <Notice icon={ShieldAlert} role="status" title="Tu segundo factor no está activo">
        <p>Te recomendamos activarlo: tu cuenta puede ver los datos de todos los hoteles.</p>
      </Notice>
      {failure && (
        <Notice icon={TriangleAlert} tone="danger">
          <p>{failure}</p>
        </Notice>
      )}
      <Button loading={starting} onClick={() => void start()}>
        Activar segundo factor
      </Button>
    </div>
  )
}

/** `/admin/cuenta/seguridad`: who the member is and their second factor (HU-36). */
export function Component() {
  const session = useSession(panelSessionStore)
  if (session === null) return null
  const { user } = session
  const details = [
    ['Nombre', user.full_name],
    ['Correo electrónico', user.email],
    ['Rol', PANEL_ROLE_LABELS[user.role]],
  ] as const

  return (
    <>
      <PageHeader title="Mi cuenta" description="Tus datos y la seguridad de tu acceso al panel." />
      <div className={accountStyles.sections}>
        <Card>
          <CardHeader title="Tus datos" />
          <dl className={accountStyles.details}>
            {details.map(([label, value]) => (
              <div key={label} className={accountStyles.detail}>
                <dt>{label}</dt>
                <dd>{value}</dd>
              </div>
            ))}
          </dl>
        </Card>
        <Card>
          <CardHeader title="Segundo factor" />
          <MfaSection enabled={user.mfa_enabled} mandatory={user.role === 'super_admin'} />
        </Card>
      </div>
    </>
  )
}
