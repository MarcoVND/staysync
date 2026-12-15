import * as Dialog from '@radix-ui/react-dialog'
import { X } from 'lucide-react'
import { useRef, type ReactNode } from 'react'

import { classNames } from '../../class-names'
import { IconButton } from '../IconButton/IconButton'
import styles from './DialogFrame.module.css'

export interface DialogFrameProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  title: string
  description?: string
  /** Buttons at the bottom (cancel / confirm). */
  footer?: ReactNode
  /** Class of the panel: Modal centers it, SidePanel pins it to the right. */
  panelClassName: string | undefined
  children: ReactNode
}

/**
 * What Modal and SidePanel share: overlay, focus trap, Escape, title, description, close button.
 * Radix Dialog does the accessibility work; the two components only decide where the panel sits.
 */
export function DialogFrame({
  open,
  onOpenChange,
  title,
  description,
  footer,
  panelClassName,
  children,
}: DialogFrameProps) {
  // Radix only returns focus to a Dialog.Trigger; these dialogs are opened from state, so remember
  // what had the focus and give it back on close.
  const focusBeforeOpening = useRef<Element | null>(null)
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className={styles.overlay} />
        <Dialog.Content
          className={classNames(styles.panel, panelClassName)}
          onOpenAutoFocus={() => {
            focusBeforeOpening.current = document.activeElement
          }}
          onCloseAutoFocus={(event) => {
            event.preventDefault()
            if (focusBeforeOpening.current instanceof HTMLElement) focusBeforeOpening.current.focus()
          }}
          // Without a description there is nothing to point to: tell Radix not to expect one.
          {...(description ? {} : { 'aria-describedby': undefined })}
        >
          <header className={styles.header}>
            <div className={styles.titles}>
              <Dialog.Title className={styles.title}>{title}</Dialog.Title>
              {description && (
                <Dialog.Description className={styles.description}>{description}</Dialog.Description>
              )}
            </div>
            <Dialog.Close asChild>
              <IconButton icon={X} label="Cerrar" />
            </Dialog.Close>
          </header>
          <div className={styles.body}>{children}</div>
          {footer && <footer className={styles.footer}>{footer}</footer>}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  )
}
