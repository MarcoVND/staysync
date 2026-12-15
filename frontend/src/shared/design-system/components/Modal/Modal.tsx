import type { ReactNode } from 'react'

import { DialogFrame } from '../Dialog/DialogFrame'
import styles from './Modal.module.css'

export interface ModalProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  title: string
  description?: string
  footer?: ReactNode
  children: ReactNode
}

/** Centered dialog for short decisions (confirm, small forms). Traps focus; Escape closes it. */
export function Modal(props: ModalProps) {
  return <DialogFrame {...props} panelClassName={styles.modal} />
}
