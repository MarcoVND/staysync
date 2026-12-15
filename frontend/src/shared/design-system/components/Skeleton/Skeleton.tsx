import type { CSSProperties } from 'react'

import { classNames } from '../../class-names'
import styles from './Skeleton.module.css'

export interface SkeletonProps {
  width?: CSSProperties['width']
  height?: CSSProperties['height']
  /** `circle` for avatars. */
  shape?: 'block' | 'circle'
  className?: string
}

/** Placeholder of content that is loading. Decorative: the container announces `aria-busy`. */
export function Skeleton({ width = '100%', height = '1rem', shape = 'block', className }: SkeletonProps) {
  return (
    <span
      aria-hidden="true"
      className={classNames(styles.skeleton, shape === 'circle' && styles.circle, className)}
      style={{ width, height }}
    />
  )
}
