import type { ReactNode } from 'react'

import { DialogFrame } from '../Dialog/DialogFrame'
import styles from './SidePanel.module.css'

export interface SidePanelProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  title: string
  description?: string
  footer?: ReactNode
  children: ReactNode
}

/** Drawer from the right for details and longer forms; full width on a phone. */
export function SidePanel(props: SidePanelProps) {
  return <DialogFrame {...props} panelClassName={styles.sidePanel} />
}
