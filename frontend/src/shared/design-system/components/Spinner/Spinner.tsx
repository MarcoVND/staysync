import styles from './Spinner.module.css'

/** Decorative: whoever uses it announces the loading state (aria-busy, role="status"...). */
export function Spinner() {
  return <span className={styles.spinner} aria-hidden="true" />
}
