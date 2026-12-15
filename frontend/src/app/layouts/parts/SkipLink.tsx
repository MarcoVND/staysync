import styles from './SkipLink.module.css'

export const MAIN_CONTENT_ID = 'contenido-principal'

/** First thing keyboard users reach: jumps over the navigation. */
export function SkipLink() {
  return (
    <a className={styles.skipLink} href={`#${MAIN_CONTENT_ID}`}>
      Saltar al contenido
    </a>
  )
}
