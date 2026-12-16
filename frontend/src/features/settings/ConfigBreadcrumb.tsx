import { ChevronRight } from 'lucide-react'
import { Link } from 'react-router'

import styles from './ConfigBreadcrumb.module.css'

export const SETTINGS_PATH = '/configuracion'

export interface ConfigBreadcrumbProps {
  /** Name of the section the user is in (the last, not linked, step). */
  current: string
}

/** «Configuración › Locaciones»: every config page links back to the hub from here. */
export function ConfigBreadcrumb({ current }: ConfigBreadcrumbProps) {
  return (
    <nav aria-label="Ruta de navegación" className={styles.breadcrumb}>
      <ol className={styles.list}>
        <li>
          <Link to={SETTINGS_PATH} className={styles.link}>
            Configuración
          </Link>
        </li>
        <li aria-hidden="true" className={styles.separator}>
          <ChevronRight size={16} />
        </li>
        <li aria-current="page" className={styles.current}>
          {current}
        </li>
      </ol>
    </nav>
  )
}
