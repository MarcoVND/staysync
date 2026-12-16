import { PageHeader } from '../../shared/design-system'
import styles from './ComponentGalleryPage.module.css'
import { ControlsSection } from './sections/ControlsSection'
import { DataSection } from './sections/DataSection'
import { FeedbackSection } from './sections/FeedbackSection'
import { FoundationsSection } from './sections/FoundationsSection'
import { LayoutSection } from './sections/LayoutSection'

/** Design system review page. Only registered in development builds (see router.tsx). */
export function Component() {
  return (
    <main className={styles.page}>
      <PageHeader
        title="Galería de componentes"
        description="Sistema de diseño de StaySync: fundamentos, componentes y layouts. Solo disponible en desarrollo."
      />
      <FoundationsSection />
      <ControlsSection />
      <DataSection />
      <FeedbackSection />
      <LayoutSection />
    </main>
  )
}
