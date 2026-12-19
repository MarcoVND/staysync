import { useMutation, useQueryClient } from '@tanstack/react-query'

import { Button, Modal, useToast } from '../../shared/design-system'
import { deactivateUser, usersQueryKeys, type UserSummary } from './users-api'

export interface DeactivateUserDialogProps {
  /** The user to deactivate; `null` keeps the dialog closed. */
  user: UserSummary | null
  onClose: () => void
}

/** Confirms «Desactivar»: explains that the sessions are closed and the history is kept. */
export function DeactivateUserDialog({ user, onClose }: DeactivateUserDialogProps) {
  const queryClient = useQueryClient()
  const { notify } = useToast()

  const deactivation = useMutation({
    mutationFn: deactivateUser,
    onSuccess: async (_deactivated, userId) => {
      notify({
        title: 'Usuario desactivado',
        description:
          user?.id === userId ? `${user.full_name} ya no puede entrar a StaySync.` : undefined,
        tone: 'success',
      })
      onClose()
      await queryClient.invalidateQueries({ queryKey: usersQueryKeys.all })
    },
    onError: () => {
      notify({
        title: 'No se pudo desactivar al usuario',
        description: 'Inténtalo de nuevo en unos momentos.',
        tone: 'danger',
      })
    },
  })

  return (
    <Modal
      open={user !== null}
      onOpenChange={(open) => {
        if (!open) onClose()
      }}
      title="Desactivar usuario"
      description={
        user
          ? `${user.full_name} dejará de poder iniciar sesión ni recuperar su contraseña.`
          : undefined
      }
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancelar
          </Button>
          <Button requiresConnection
            variant="danger"
            loading={deactivation.isPending}
            onClick={() => {
              if (user) deactivation.mutate(user.id)
            }}
          >
            Desactivar
          </Button>
        </>
      }
    >
      <ul>
        <li>Se cerrarán sus sesiones abiertas de inmediato.</li>
        <li>Se conserva su historial: reservaciones, pagos y cortes.</li>
        <li>Puedes reactivarlo cuando quieras.</li>
      </ul>
    </Modal>
  )
}
