import { useQuery } from '@tanstack/react-query'

import { Card, CardHeader, PageHeader, PageState } from '../../shared/design-system'
import { fetchHealth } from './health-api'
import styles from './HomePage.module.css'

export function Component() {
  const { data, isPending, isError, refetch } = useQuery({
    queryKey: ['health'],
    queryFn: fetchHealth,
  })

  return (
    <>
      <PageHeader title="Inicio" description="Resumen de la operación del hotel." />
      <PageState
        isLoading={isPending}
        isError={isError}
        errorMessage="No se pudo conectar con la API."
        onRetry={() => void refetch()}
      >
        {data && (
          <Card>
            <CardHeader title="Estado del sistema" />
            <p className={styles.status}>
              Estado de la API: <strong>{data.status}</strong> · Base de datos:{' '}
              <strong>{data.database}</strong> · Versión {data.version}
            </p>
          </Card>
        )}
      </PageState>
    </>
  )
}
