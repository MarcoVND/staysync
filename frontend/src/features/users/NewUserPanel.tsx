import { useMutation, useQueryClient } from '@tanstack/react-query'

import { Button, SidePanel, useToast } from '../../shared/design-system'
import { UserForm } from './UserForm'
import { isFieldError } from './user-form-errors'
import { EMPTY_USER_FORM_VALUES } from './user-form-schema'
import { createUser, usersQueryKeys } from './users-api'

const FORM_ID = 'new-user-form'

export const USER_CREATED_MESSAGE =
  'Usuario creado. Le enviamos un correo para definir su contraseña.'

export interface NewUserPanelProps {
  open: boolean
  onOpenChange: (open: boolean) => void
}

/** «Nuevo usuario»: the shared user form, empty, in a side panel. */
export function NewUserPanel({ open, onOpenChange }: NewUserPanelProps) {
  const queryClient = useQueryClient()
  const { notify } = useToast()

  const creation = useMutation({
    mutationFn: createUser,
    onSuccess: async () => {
      notify({ title: USER_CREATED_MESSAGE, tone: 'success' })
      onOpenChange(false)
      await queryClient.invalidateQueries({ queryKey: usersQueryKeys.all })
    },
    onError: (error) => {
      if (isFieldError(error)) return
      notify({
        title: 'No se pudo crear el usuario',
        description: 'Revisa tu conexión e inténtalo de nuevo.',
        tone: 'danger',
      })
    },
  })

  function handleOpenChange(next: boolean) {
    if (!next) creation.reset() // an error of this attempt must not greet the next one
    onOpenChange(next)
  }

  return (
    <SidePanel
      open={open}
      onOpenChange={handleOpenChange}
      title="Nuevo usuario"
      description="Le enviaremos un correo con un enlace para que defina su contraseña."
      footer={
        <>
          <Button
            variant="secondary"
            onClick={() => {
              handleOpenChange(false)
            }}
          >
            Cancelar
          </Button>
          <Button type="submit" form={FORM_ID} loading={creation.isPending}>
            Crear usuario
          </Button>
        </>
      }
    >
      <UserForm
        formId={FORM_ID}
        initialValues={EMPTY_USER_FORM_VALUES}
        onSubmit={(input) => {
          creation.mutate(input)
        }}
        serverError={creation.error}
      />
    </SidePanel>
  )
}
