import { useQuery } from '@tanstack/react-query'

import { fetchHealth } from './health-api'

export function Component() {
  const { data, isPending, isError } = useQuery({ queryKey: ['health'], queryFn: fetchHealth })

  return (
    <main>
      <h1>StaySync</h1>
      {isPending && <p>Comprobando el estado de la API…</p>}
      {isError && <p role="alert">No se pudo conectar con la API.</p>}
      {data && (
        <p>
          Estado de la API: <strong>{data.status}</strong> · Base de datos:{' '}
          <strong>{data.database}</strong> · Versión {data.version}
        </p>
      )}
    </main>
  )
}
