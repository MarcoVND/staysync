import { createContext, useContext } from 'react'

export type ToastTone = 'success' | 'danger' | 'info' | 'warning'

export interface ToastOptions {
  title: string
  description?: string
  tone?: ToastTone
}

export interface ToastApi {
  notify: (toast: ToastOptions) => void
}

export const ToastContext = createContext<ToastApi | null>(null)

/** `const { notify } = useToast(); notify({ title: 'Reservación guardada', tone: 'success' })` */
export function useToast(): ToastApi {
  const api = useContext(ToastContext)
  if (api === null) throw new Error('useToast must be used inside <ToastProvider>.')
  return api
}
