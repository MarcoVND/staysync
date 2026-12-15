import { Inbox, TriangleAlert, type LucideIcon } from 'lucide-react'
import type { ReactNode } from 'react'

import { Button } from '../Button/Button'
import { EmptyState } from '../EmptyState/EmptyState'
import { Skeleton } from '../Skeleton/Skeleton'
import { VisuallyHidden } from '../VisuallyHidden/VisuallyHidden'
import styles from './PageState.module.css'

export interface PageEmptyContent {
  title: string
  description?: string
  icon?: LucideIcon
  action?: ReactNode
}

export interface PageStateProps {
  isLoading?: boolean
  isError?: boolean
  /** The request worked but there is nothing to show. */
  isEmpty?: boolean
  /** What to say when there is nothing to show. Required in practice: be specific. */
  empty?: PageEmptyContent
  /** Message under the error title. */
  errorMessage?: string
  /** Shows the «Reintentar» button. */
  onRetry?: () => void
  /** Content of the screen, only rendered when none of the states above applies. */
  children: ReactNode
}

const DEFAULT_EMPTY: PageEmptyContent = { title: 'No hay nada que mostrar', icon: Inbox }

/**
 * RULE: every screen that loads data renders its content inside PageState, so loading, empty and
 * error look and behave the same everywhere. Priority: loading, then error, then empty.
 */
export function PageState({
  isLoading = false,
  isError = false,
  isEmpty = false,
  empty = DEFAULT_EMPTY,
  errorMessage = 'Intenta de nuevo en unos momentos.',
  onRetry,
  children,
}: PageStateProps) {
  if (isLoading) {
    return (
      <div role="status" aria-busy="true" className={styles.loading}>
        <VisuallyHidden>Cargando…</VisuallyHidden>
        <Skeleton width="40%" height="1.75rem" />
        <Skeleton height="6rem" />
        <Skeleton height="6rem" />
      </div>
    )
  }
  if (isError) {
    return (
      <div role="alert">
        <EmptyState
          icon={TriangleAlert}
          title="No se pudo cargar la información"
          description={errorMessage}
          action={onRetry && <Button onClick={onRetry}>Reintentar</Button>}
        />
      </div>
    )
  }
  if (isEmpty) return <EmptyState {...empty} />
  return <>{children}</>
}
