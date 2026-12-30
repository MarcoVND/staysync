import { Compass, Lock, RefreshCw, TriangleAlert, WifiOff } from 'lucide-react'

import { Button, ButtonLink } from '../../shared/design-system'
import { SystemScreen } from './SystemScreen'

export interface HomeLinkProps {
  /** Where «Volver al inicio» goes: the landing path of the role. */
  homePath?: string
}

function HomeLink({ homePath = '/' }: HomeLinkProps) {
  return (
    <ButtonLink to={homePath} variant="secondary">
      Volver al inicio
    </ButtonLink>
  )
}

export interface ForbiddenScreenProps extends HomeLinkProps {
  /** Who can review the permissions. */
  contact?: string
}

export function ForbiddenScreen({ homePath, contact = 'al gerente del hotel' }: ForbiddenScreenProps) {
  return (
    <SystemScreen
      code="403"
      icon={Lock}
      title="Sin permiso"
      description={`Tu rol no tiene acceso a esta pantalla. Si crees que es un error, pide ${contact} que revise tus permisos.`}
      actions={<HomeLink homePath={homePath} />}
    />
  )
}

export function NotFoundScreen({ homePath }: HomeLinkProps) {
  return (
    <SystemScreen
      code="404"
      icon={Compass}
      title="Página no encontrada"
      description="La dirección que buscas no existe o ya no está disponible."
      actions={<HomeLink homePath={homePath} />}
    />
  )
}

export interface RetryProps extends HomeLinkProps {
  onRetry: () => void
}

export function OfflineScreen({ onRetry, homePath }: RetryProps) {
  return (
    <SystemScreen
      icon={WifiOff}
      title="Sin conexión"
      description="No pudimos comunicarnos con StaySync. Revisa tu conexión a internet e inténtalo de nuevo."
      actions={
        <>
          <Button icon={RefreshCw} onClick={onRetry}>
            Reintentar
          </Button>
          <HomeLink homePath={homePath} />
        </>
      }
    />
  )
}

export function UnexpectedErrorScreen({ onRetry, homePath }: RetryProps) {
  return (
    <SystemScreen
      icon={TriangleAlert}
      title="Algo salió mal"
      description="Ocurrió un error inesperado. Puedes intentarlo de nuevo o volver al inicio."
      actions={
        <>
          <Button icon={RefreshCw} onClick={onRetry}>
            Reintentar
          </Button>
          <HomeLink homePath={homePath} />
        </>
      }
    />
  )
}
