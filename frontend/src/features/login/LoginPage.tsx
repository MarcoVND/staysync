import { useSearchParams } from 'react-router'

const REASON_MESSAGES: Record<string, string> = {
  'sesion-expirada': 'Tu sesión expiró',
  'hotel-suspendido': 'Hotel suspendido, contacta a StaySync',
}

/** Placeholder: it only explains why the user came back. The login form is HU-01. */
export function Component() {
  const [searchParams] = useSearchParams()
  const reason = searchParams.get('motivo')
  const message = reason === null ? undefined : REASON_MESSAGES[reason]

  return (
    <main>
      <h1>Iniciar sesión</h1>
      {message && <p role="alert">{message}</p>}
    </main>
  )
}
