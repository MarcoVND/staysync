import { useEffect, useState } from 'react'

import { ApiError } from '../../shared/api'
import {
  endPanelSession,
  keepPanelSessionAlive,
  logoutPanelUser,
  panelIdleDeadline,
} from '../../shared/auth'
import { Button, Modal } from '../../shared/design-system'
import styles from './Platform.module.css'

export const WARNING_MS = 60_000
const TICK_MS = 1000

/**
 * Warns one minute before the API closes the session for inactivity. It compares clocks instead of
 * counting ticks: a sleeping laptop or a background tab still gets it right.
 */
export function IdleSessionWarning() {
  const [remainingMs, setRemainingMs] = useState<number | null>(null)
  const [renewing, setRenewing] = useState(false)

  useEffect(() => {
    const timer = window.setInterval(() => {
      const remaining = panelIdleDeadline() - Date.now()
      if (remaining > WARNING_MS) setRemainingMs(null)
      else if (remaining > 0) setRemainingMs(remaining)
      else {
        // Never renew here: a forgotten tab would keep the session open forever.
        window.clearInterval(timer)
        endPanelSession()
      }
    }, TICK_MS)
    return () => {
      window.clearInterval(timer)
    }
  }, [])

  async function stay() {
    setRenewing(true)
    try {
      await keepPanelSessionAlive()
      setRemainingMs(null)
    } catch (error) {
      // Without connection the countdown goes on and the person can try again.
      if (error instanceof ApiError) endPanelSession()
    } finally {
      setRenewing(false)
    }
  }

  const seconds = Math.ceil((remainingMs ?? 0) / 1000)
  return (
    <Modal
      open={remainingMs !== null}
      onOpenChange={(open) => {
        if (!open) void stay()
      }}
      title="Tu sesión está por cerrarse"
      description="Llevas un rato sin actividad. Por seguridad, cerraremos tu sesión en un minuto."
      footer={
        <div className={styles.actions}>
          <Button variant="ghost" onClick={() => void logoutPanelUser()}>
            Cerrar sesión
          </Button>
          <Button loading={renewing} onClick={() => void stay()}>
            Seguir conectado
          </Button>
        </div>
      }
    >
      {/* `timer` is not announced every second, unlike a live region. */}
      <p role="timer" className={styles.countdown}>
        Quedan {seconds} {seconds === 1 ? 'segundo' : 'segundos'}
      </p>
    </Modal>
  )
}
