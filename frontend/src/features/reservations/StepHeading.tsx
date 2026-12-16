import { useEffect, useRef } from 'react'

import styles from './NewReservationPage.module.css'

/** The heading of a step. It takes focus when the step opens, so keyboard and screen reader users land on it. */
export function StepHeading({ children, autoFocus = true }: { children: string; autoFocus?: boolean }) {
  const heading = useRef<HTMLHeadingElement>(null)
  useEffect(() => {
    if (autoFocus) heading.current?.focus()
  }, [autoFocus])
  return (
    <h2 ref={heading} tabIndex={-1} className={styles.stepHeading}>
      {children}
    </h2>
  )
}
