import { WifiOff } from 'lucide-react'

import styles from './OfflineBanner.module.css'
import { OFFLINE_MESSAGE, useOnlineStatus } from './use-online-status'

/** Fixed notice while the browser has no internet; nothing is rendered when it does. */
export function OfflineBanner() {
  const online = useOnlineStatus()
  if (online) return null
  return (
    <div role="status" className={styles.banner}>
      <WifiOff size={18} aria-hidden="true" />
      <span>{OFFLINE_MESSAGE}</span>
    </div>
  )
}
