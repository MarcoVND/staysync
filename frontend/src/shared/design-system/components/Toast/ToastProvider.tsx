import * as RadixToast from '@radix-ui/react-toast'
import { CircleCheck, Info, TriangleAlert, X, OctagonAlert, type LucideIcon } from 'lucide-react'
import { useCallback, useMemo, useState, type ReactNode } from 'react'

import styles from './Toast.module.css'
import { ToastContext, type ToastOptions, type ToastTone } from './toast-context'

interface ToastItem extends ToastOptions {
  id: number
}

const TONE_ICONS: Record<ToastTone, LucideIcon> = {
  success: CircleCheck,
  danger: OctagonAlert,
  info: Info,
  warning: TriangleAlert,
}

/** Errors stay longer: they are the ones people need time to read. */
const DURATION_MS: Record<ToastTone, number> = {
  success: 5000,
  info: 5000,
  warning: 8000,
  danger: 8000,
}

let nextToastId = 0

/** Renders the toasts in a live region (Radix Toast): screen readers announce them. */
export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([])

  const notify = useCallback((toast: ToastOptions) => {
    nextToastId += 1
    const item = { ...toast, id: nextToastId }
    setToasts((current) => [...current, item])
  }, [])

  const remove = useCallback((id: number) => {
    setToasts((current) => current.filter((toast) => toast.id !== id))
  }, [])

  const api = useMemo(() => ({ notify }), [notify])

  return (
    <ToastContext value={api}>
      <RadixToast.Provider label="Aviso" swipeDirection="right">
        {children}
        {toasts.map(({ id, title, description, tone = 'info' }) => {
          const Icon = TONE_ICONS[tone]
          return (
            <RadixToast.Root
              key={id}
              className={`${styles.toast} ${styles[tone]}`}
              type={tone === 'danger' ? 'foreground' : 'background'}
              duration={DURATION_MS[tone]}
              onOpenChange={(open) => {
                if (!open) remove(id)
              }}
            >
              <Icon className={styles.icon} size={20} aria-hidden="true" />
              <div className={styles.text}>
                <RadixToast.Title className={styles.title}>{title}</RadixToast.Title>
                {description && (
                  <RadixToast.Description className={styles.description}>
                    {description}
                  </RadixToast.Description>
                )}
              </div>
              <RadixToast.Close className={styles.close} aria-label="Cerrar aviso">
                <X size={18} aria-hidden="true" />
              </RadixToast.Close>
            </RadixToast.Root>
          )
        })}
        <RadixToast.Viewport className={styles.viewport} label="Avisos ({hotkey})" />
      </RadixToast.Provider>
    </ToastContext>
  )
}
