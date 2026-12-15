import type { ReactNode } from 'react'

import styles from './GallerySection.module.css'

export interface GallerySectionProps {
  id: string
  title: string
  description?: string
  children: ReactNode
}

export function GallerySection({ id, title, description, children }: GallerySectionProps) {
  return (
    <section className={styles.section} aria-labelledby={`${id}-title`} id={id}>
      <h2 id={`${id}-title`} className={styles.title}>
        {title}
      </h2>
      {description && <p className={styles.description}>{description}</p>}
      <div className={styles.body}>{children}</div>
    </section>
  )
}

/** A labelled sample inside a section. */
export function GallerySample({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className={styles.sample}>
      <p className={styles.sampleLabel}>{label}</p>
      <div className={styles.sampleBody}>{children}</div>
    </div>
  )
}
