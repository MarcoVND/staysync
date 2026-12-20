import { useMutation, useQueryClient } from '@tanstack/react-query'

import { ApiError } from '../../shared/api'
import { Button, Modal, useToast } from '../../shared/design-system'
import { resendInvitation, usersQueryKeys, type UserSummary } from './users-api'

const USER_ALREADY_ACTIVE_CODE = 'user_already_active'

export interface ResendInvitationDialogProps {
  /** The user to invite again; `null` keeps the dialog closed. */
  user: UserSummary | null
  onClose: () => void
}

/** Confirms «Reenviar invitación»: the previous link stops working. */
export function ResendInvitationDialog({ user, onClose }: ResendInvitationDialogProps) {
  const queryClient = useQueryClient()
  const { notify } = useToast()

  const resend = useMutation({
    mutationFn: resendInvitation,
    onSuccess: () => {
      notify({
        title: 'Invitación reenviada',
        description: `Enviamos un nuevo enlace a ${user?.email ?? 'su correo'}. El anterior dejó de funcionar.`,
        tone: 'success',
      })
      onClose()
    },
    onError: async (error) => {
      const alreadyActive = error instanceof ApiError && error.code === USER_ALREADY_ACTIVE_CODE
      notify({
        title: alreadyActive ? 'Este usuario ya definió su contraseña' : 'No se pudo reenviar la invitación',
        description: alreadyActive ? undefined : 'Inténtalo de nuevo en unos momentos.',
        tone: alreadyActive ? 'info' : 'danger',
      })
      if (alreadyActive) {
        onClose()
        await queryClient.invalidateQueries({ queryKey: usersQueryKeys.all })
      }
    },
  })

  return (
    <Modal
      open={user !== null}
      onOpenChange={(open) => {
        if (!open) onClose()
      }}
      title="Reenviar invitación"
      description={
        user
          ? `Enviaremos un nuevo enlace a ${user.email} para que defina su contraseña. El enlace anterior dejará de funcionar.`
          : undefined
      }
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancelar
          </Button>
          <Button requiresConnection
            loading={resend.isPending}
            onClick={() => {
              if (user) resend.mutate(user.id)
            }}
          >
            Reenviar invitación
          </Button>
        </>
      }
    >
      {user && <p>¿Reenviar la invitación a {user.full_name}?</p>}
    </Modal>
  )
}
