import { Copy } from 'lucide-react'
import { QRCodeSVG } from 'qrcode.react'
import { useState } from 'react'

import type { MfaSetupData } from '../../shared/auth'
import { Button } from '../../shared/design-system'
import { CodeForm } from './CodeForm'
import styles from './Platform.module.css'

export interface MfaSetupStepsProps {
  setup: MfaSetupData
  onActivate: (code: string) => Promise<void>
}

/** Groups of four, easier to type by hand; the button copies it without spaces. */
function readableSecret(secret: string): string {
  return secret.match(/.{1,4}/g)?.join(' ') ?? secret
}

export function MfaSetupSteps({ setup, onActivate }: MfaSetupStepsProps) {
  const [copyMessage, setCopyMessage] = useState('')

  async function copySecret() {
    try {
      await navigator.clipboard.writeText(setup.secret)
      setCopyMessage('Clave copiada')
    } catch {
      setCopyMessage('No se pudo copiar. Selecciona la clave y cópiala a mano.')
    }
  }

  return (
    <div className={styles.setup}>
      <p>
        Escanea el código con una app autenticadora, como Google Authenticator o 1Password.
      </p>
      <div className={styles.qr}>
        <QRCodeSVG
          value={setup.otpauth_uri}
          size={192}
          level="M"
          marginSize={4}
          role="img"
          title="Código QR para tu app autenticadora"
        />
      </div>
      <div className={styles.secret}>
        <p>¿No puedes escanearlo? Escribe esta clave en la app:</p>
        <code className={styles.secretValue}>{readableSecret(setup.secret)}</code>
        <Button variant="ghost" icon={Copy} requiresConnection={false} onClick={() => void copySecret()}>
          Copiar clave
        </Button>
        <p role="status" className={styles.hint}>
          {copyMessage}
        </p>
      </div>
      <CodeForm submitLabel="Activar segundo factor" onSubmit={onActivate} />
    </div>
  )
}
