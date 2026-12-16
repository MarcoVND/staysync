import { Link } from 'react-router'

import { PageHeader } from '../../shared/design-system'
import { SETTINGS_SECTIONS, type SettingsSection } from './settings-sections'
import styles from './SettingsPage.module.css'

const COMING_SOON = 'Próximamente'

/** `/configuracion`: the manager's hub. Each card opens a section; the unbuilt ones are disabled. */
export function Component() {
  return (
    <>
      <PageHeader
        title="Configuración"
        description="Define el inventario, las tarifas y el personal del hotel."
      />
      <SettingsGrid sections={SETTINGS_SECTIONS} />
    </>
  )
}

export interface SettingsGridProps {
  sections: readonly SettingsSection[]
}

/** The cards of the hub. A section without a `path` is a disabled card that says «Próximamente». */
export function SettingsGrid({ sections }: SettingsGridProps) {
  return (
    <ul className={styles.grid}>
      {sections.map((section) => (
        <li key={section.id} className={styles.item}>
          <SectionCard section={section} />
        </li>
      ))}
    </ul>
  )
}

function SectionCard({ section }: { section: SettingsSection }) {
  const { icon: Icon, title, description, path } = section
  const content = (
    <>
      <span className={styles.icon}>
        <Icon size={22} aria-hidden="true" />
      </span>
      <span className={styles.texts}>
        <span className={styles.title}>{title}</span>
        <span className={styles.description}>{description}</span>
      </span>
    </>
  )

  if (path === null) {
    // Not a link: it must not be reachable by keyboard nor announced as one. «Próximamente» is text.
    return (
      <div className={`${styles.card} ${styles.disabled}`} aria-disabled="true">
        {content}
        <span className={styles.soon}>{COMING_SOON}</span>
      </div>
    )
  }
  return (
    <Link to={path} className={`${styles.card} ${styles.link}`}>
      {content}
    </Link>
  )
}
