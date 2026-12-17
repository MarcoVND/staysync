import type { ReactNode } from 'react'
import type { Blocker } from 'react-router'

import { Button, Modal } from '../../shared/design-system'
import styles from './NewReservationPage.module.css'

interface LeaveDialogProps {
  blocker: Blocker
  title: string
  description: string
  /** What happens if they leave, shown in the body. */
  children: ReactNode
}

/** The confirmation `useLeaveGuard` opens: «Seguir editando» or «Salir». */
export function LeaveDialog({ blocker, title, description, children }: LeaveDialogProps) {
  return (
    <Modal
      open={blocker.state === 'blocked'}
      onOpenChange={(open) => {
        if (!open) blocker.reset?.()
      }}
      title={title}
      description={description}
      footer={
        <>
          <Button
            variant="secondary"
            onClick={() => {
              blocker.reset?.()
            }}
          >
            Seguir editando
          </Button>
          <Button
            variant="danger"
            onClick={() => {
              blocker.proceed?.()
            }}
          >
            Salir
          </Button>
        </>
      }
    >
      <p className={styles.leaveText}>{children}</p>
    </Modal>
  )
}
