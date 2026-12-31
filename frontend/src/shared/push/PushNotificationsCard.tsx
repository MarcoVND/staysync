import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Bell, BellOff } from 'lucide-react'

import { Button, Card, CardHeader, PageState, useToast } from '../design-system'
import { activatePush, deactivatePush, pushSupport, readPushDevice } from './push-device'
import styles from './PushNotificationsCard.module.css'

const PUSH_DEVICE_KEY = ['push-device'] as const

const TITLE = 'Notificaciones en este dispositivo'
const DESCRIPTION = 'Recibe los avisos aunque StaySync esté cerrado.'

const TRY_AGAIN = 'Inténtalo de nuevo en unos momentos.'
const PUSH_SERVICE_OFF =
  'Tu navegador no pudo conectarse a su servicio de notificaciones. Si usas Brave, activa «Usar los servicios de Google para la mensajería push» en Configuración → Privacidad y seguridad.'

/** `AbortError`: the browser could not reach its push service. Brave has it turned off by default. */
function activationProblem(error: Error): string {
  return error.name === 'AbortError' ? PUSH_SERVICE_OFF : TRY_AGAIN
}

/** Turns the pushes of this browser on and off (TEC-09). It is in «Mi cuenta» and in «Notificaciones». */
export function PushNotificationsCard() {
  const support = pushSupport()
  return (
    <Card aria-label={TITLE}>
      <CardHeader title={TITLE} description={DESCRIPTION} />
      <div className={styles.content}>
        {support === 'supported' && <PushSwitch />}
        {support === 'install-required' && (
          <>
            <p>En iPhone y iPad, primero agrega StaySync a la pantalla de inicio:</p>
            <ol>
              <li>Abre StaySync en Safari.</li>
              <li>Toca el botón Compartir.</li>
              <li>Elige «Agregar a inicio».</li>
              <li>Abre StaySync desde su icono e inicia sesión.</li>
              <li>Vuelve a «Notificaciones» y toca «Activar notificaciones».</li>
            </ol>
          </>
        )}
        {support === 'unsupported' && <p>Este navegador no permite recibir notificaciones.</p>}
      </div>
    </Card>
  )
}

function PushSwitch() {
  const queryClient = useQueryClient()
  const { notify } = useToast()
  const device = useQuery({
    queryKey: PUSH_DEVICE_KEY,
    queryFn: readPushDevice,
    // The permission changes outside the app: read it again when the person comes back from the settings.
    refetchOnWindowFocus: 'always',
  })
  const refresh = () => queryClient.invalidateQueries({ queryKey: PUSH_DEVICE_KEY })

  const activation = useMutation({
    mutationFn: activatePush,
    onSuccess: (permission) => {
      if (permission === 'granted') notify({ title: 'Notificaciones activadas', tone: 'success' })
    },
    onError: (error) => {
      notify({
        title: 'No se pudieron activar las notificaciones',
        description: activationProblem(error),
        tone: 'danger',
      })
    },
    onSettled: refresh,
  })
  const deactivation = useMutation({
    mutationFn: deactivatePush,
    onSuccess: () => {
      notify({ title: 'Notificaciones desactivadas', tone: 'success' })
    },
    onError: () => {
      notify({
        title: 'No se pudieron desactivar las notificaciones',
        description: TRY_AGAIN,
        tone: 'danger',
      })
    },
    onSettled: refresh,
  })

  return (
    <PageState
      isLoading={device.isPending}
      isError={device.isError && device.data === undefined}
      errorMessage="No pudimos revisar las notificaciones. Inténtalo de nuevo."
      onRetry={() => void device.refetch()}
    >
      {device.data && renderState(device.data)}
    </PageState>
  )

  function renderState({ publicKey, permission, active }: NonNullable<typeof device.data>) {
    if (publicKey === null) {
      return <p>Las notificaciones todavía no están disponibles en tu hotel.</p>
    }
    if (permission === 'denied') {
      return (
        <p>
          Bloqueaste las notificaciones de StaySync. Permítelas en la configuración del sitio en tu
          navegador y vuelve a esta pantalla.
        </p>
      )
    }
    if (active) {
      return (
        <>
          <p>Están activadas. Se desactivan al cerrar sesión.</p>
          <Button
            variant="secondary"
            size="lg"
            icon={BellOff}
            requiresConnection
            loading={deactivation.isPending}
            onClick={() => {
              deactivation.mutate()
            }}
          >
            Desactivar
          </Button>
        </>
      )
    }
    return (
      <Button
        size="lg"
        icon={Bell}
        requiresConnection
        loading={activation.isPending}
        onClick={() => {
          activation.mutate(publicKey)
        }}
      >
        Activar notificaciones
      </Button>
    )
  }
}
