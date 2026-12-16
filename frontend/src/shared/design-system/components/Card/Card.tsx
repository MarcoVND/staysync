import type { ComponentProps, ReactNode } from 'react'

import { classNames } from '../../class-names'
import styles from './Card.module.css'

export interface CardProps extends ComponentProps<'section'> {
  padding?: 'none' | 'md'
}

/** A bordered surface. Structure with borders, not shadows: shadows are for floating things. */
export function Card({ padding = 'md', className, ...rest }: CardProps) {
  return (
    <section
      className={classNames(styles.card, padding === 'md' && styles.padded, className)}
      {...rest}
    />
  )
}

export interface CardHeaderProps {
  title: string
  description?: string
  /** Buttons or links aligned to the end. */
  actions?: ReactNode
  headingLevel?: 2 | 3 | 4
}

export function CardHeader({ title, description, actions, headingLevel = 2 }: CardHeaderProps) {
  const Heading = `h${headingLevel}` as const
  return (
    <header className={styles.header}>
      <div className={styles.titles}>
        <Heading className={styles.title}>{title}</Heading>
        {description && <p className={styles.description}>{description}</p>}
      </div>
      {actions && <div className={styles.actions}>{actions}</div>}
    </header>
  )
}
