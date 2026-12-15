import { Hammer } from 'lucide-react'

import { PageHeader, PageState } from '../../shared/design-system'

export interface PlaceholderPageProps {
  title: string
  description: string
}

/** A module that is not built yet: it already has its place in the menu, its h1 and its empty state. */
export function PlaceholderPage({ title, description }: PlaceholderPageProps) {
  return (
    <>
      <PageHeader title={title} description={description} />
      <PageState
        isEmpty
        empty={{
          icon: Hammer,
          title: 'Este módulo llegará pronto',
          description: 'Estamos preparando esta pantalla. Mientras tanto, puedes seguir usando el resto de StaySync.',
        }}
      >
        {null}
      </PageState>
    </>
  )
}
