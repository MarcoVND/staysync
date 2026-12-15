import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect } from 'react'
import { useForm, useWatch } from 'react-hook-form'

import { ApiError } from '../../shared/api'
import { ROLE_LABELS, type HotelRole } from '../../shared/auth'
import {
  Button,
  FormField,
  Select,
  SidePanel,
  TextField,
  useToast,
  type SelectOption,
} from '../../shared/design-system'
import { newUserSchema, type NewUserFormValues } from './new-user-schema'
import { createUser, fetchLocations, usersQueryKeys } from './users-api'

const FORM_ID = 'new-user-form'
const EMAIL_UNAVAILABLE_CODE = 'email_unavailable'
const SERVER_FIELDS = ['full_name', 'email', 'location_id'] as const

const ROLE_OPTIONS: readonly SelectOption[] = (Object.keys(ROLE_LABELS) as HotelRole[]).map(
  (role) => ({ value: role, label: ROLE_LABELS[role] }),
)

const EMPTY_VALUES: NewUserFormValues = { full_name: '', email: '', role: '', location_id: '' }

export const USER_CREATED_MESSAGE = 'Usuario creado. Le enviamos un correo para definir su contraseña.'

/** First message of a field in the `details` of a 422 or 409 answer, if there is one. */
function fieldMessage(error: ApiError, field: string): string | undefined {
  const messages = error.details?.[field]
  return Array.isArray(messages) && typeof messages[0] === 'string' ? messages[0] : undefined
}

export interface NewUserPanelProps {
  open: boolean
  onOpenChange: (open: boolean) => void
}

/** «Nuevo usuario»: name, email and role; the location only when the role is housekeeping. */
export function NewUserPanel({ open, onOpenChange }: NewUserPanelProps) {
  const queryClient = useQueryClient()
  const { notify } = useToast()
  const {
    register,
    handleSubmit,
    control,
    reset,
    setError,
    formState: { errors },
  } = useForm<NewUserFormValues>({
    resolver: zodResolver(newUserSchema),
    defaultValues: EMPTY_VALUES,
  })
  const isHousekeeping = useWatch({ control, name: 'role' }) === 'housekeeping'

  useEffect(() => {
    if (!open) reset(EMPTY_VALUES)
  }, [open, reset])

  const locations = useQuery({
    queryKey: usersQueryKeys.locations,
    queryFn: fetchLocations,
    enabled: open && isHousekeeping,
  })

  const creation = useMutation({
    mutationFn: createUser,
    onSuccess: async () => {
      notify({ title: USER_CREATED_MESSAGE, tone: 'success' })
      onOpenChange(false)
      await queryClient.invalidateQueries({ queryKey: usersQueryKeys.all })
    },
    onError: (error) => {
      if (error instanceof ApiError) {
        const fieldErrors = SERVER_FIELDS.filter((field) => fieldMessage(error, field))
        for (const field of fieldErrors) {
          setError(field, { type: 'server', message: fieldMessage(error, field) })
        }
        if (error.code === EMAIL_UNAVAILABLE_CODE && !fieldMessage(error, 'email')) {
          setError('email', { type: 'server', message: error.message })
        }
        if (fieldErrors.length > 0 || error.code === EMAIL_UNAVAILABLE_CODE) return
      }
      notify({
        title: 'No se pudo crear el usuario',
        description: 'Revisa tu conexión e inténtalo de nuevo.',
        tone: 'danger',
      })
    },
  })

  function submit(values: NewUserFormValues) {
    const role = values.role as HotelRole
    creation.mutate({
      full_name: values.full_name.trim(),
      email: values.email.trim(),
      role,
      location_id: role === 'housekeeping' ? Number(values.location_id) : null,
    })
  }

  const locationOptions: SelectOption[] = (locations.data ?? []).map((location) => ({
    value: String(location.id),
    label: location.name,
  }))
  const noActiveLocations = locations.isSuccess && locationOptions.length === 0

  return (
    <SidePanel
      open={open}
      onOpenChange={onOpenChange}
      title="Nuevo usuario"
      description="Le enviaremos un correo con un enlace para que defina su contraseña."
      footer={
        <>
          <Button
            variant="secondary"
            onClick={() => {
              onOpenChange(false)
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
      <form
        id={FORM_ID}
        noValidate
        onSubmit={(event) => {
          void handleSubmit(submit)(event)
        }}
      >
        <FormField label="Nombre completo" error={errors.full_name?.message} required>
          <TextField autoComplete="off" {...register('full_name')} />
        </FormField>
        <FormField label="Correo electrónico" error={errors.email?.message} required>
          <TextField
            type="email"
            autoComplete="off"
            inputMode="email"
            autoCapitalize="none"
            spellCheck={false}
            {...register('email')}
          />
        </FormField>
        <FormField label="Rol" error={errors.role?.message} required>
          <Select options={ROLE_OPTIONS} placeholder="Selecciona un rol" {...register('role')} />
        </FormField>
        {isHousekeeping && (
          <FormField
            label="Locación"
            error={
              errors.location_id?.message ??
              (locations.isError ? 'No se pudieron cargar las locaciones' : undefined)
            }
            help={
              noActiveLocations
                ? 'El hotel no tiene locaciones activas. Crea una antes de dar de alta personal de limpieza.'
                : undefined
            }
            required
          >
            <Select
              options={locationOptions}
              placeholder={locations.isPending ? 'Cargando locaciones…' : 'Selecciona una locación'}
              disabled={locations.isPending || noActiveLocations}
              {...register('location_id')}
            />
          </FormField>
        )}
        {isHousekeeping && locations.isError && (
          <Button
            variant="secondary"
            onClick={() => {
              void locations.refetch()
            }}
          >
            Reintentar
          </Button>
        )}
      </form>
    </SidePanel>
  )
}
