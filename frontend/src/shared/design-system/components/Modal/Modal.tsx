import type { ReactNode } from 'react'

import { classNames } from '../../class-names'
import { DialogFrame } from '../Dialog/DialogFrame'
import styles from './Modal.module.css'

export interface ModalProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  title: string
  description?: string
  footer?: ReactNode
  /** `lg` is for something to look at, such as a photo. */
  size?: 'md' | 'lg'
  children: ReactNode
}

/** Centered dialog for short decisions (confirm, small forms). Traps focus; Escape closes it. */
export function Modal({ size = 'md', ...props }: ModalProps) {
  return <DialogFrame {...props} panelClassName={classNames(styles.modal, size === 'lg' && styles.lg)} />
}
