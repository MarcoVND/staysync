import { zodResolver } from '@hookform/resolvers/zod'
import { useQuery } from '@tanstack/react-query'
import { TriangleAlert } from 'lucide-react'
import { useEffect } from 'react'
import { useForm, useWatch } from 'react-hook-form'

import { ApiError } from '../../shared/api'
import { ROLE_LABELS, type HotelRole } from '../../shared/auth'
import { FormField, Select, TextField, Button, type SelectOption } from '../../shared/design-system'
import { Notice } from '../../shared/standalone'
import {
  EMAIL_UNAVAILABLE_CODE,
  SERVER_FIELDS,
  SESSIONS_WILL_CLOSE_MESSAGE,
} from './user-form-errors'
import { userFormSchema, type UserFormValues } from './user-form-schema'
import { fetchLocations, usersQueryKeys, type NewUserInput } from './users-api'

const ROLE_OPTIONS: readonly SelectOption[] = (Object.keys(ROLE_LABELS) as HotelRole[]).map(
  (role) => ({ value: role, label: ROLE_LABELS[role] }),
)

export interface UserFormProps {
  /** Id of the `<form>`, so a button outside it (a panel or card footer) can submit it. */
  formId: string
  /** Empty to create a user; the saved values to edit one. */
  initialValues: UserFormValues
  /** Called with the validated values, as the API takes them. */
  onSubmit: (input: NewUserInput) => void
  /** Error of the last save request: the messages of the API appear next to their field. */
  serverError?: unknown
  /** Role of the user as saved. Choosing another one warns that their sessions will be closed. */
  savedRole?: HotelRole
  /** Disables the role select and says why (a manager cannot change their own role). */
  roleLockedReason?: string
  /** Extra hint under the email (for example, that changing it sends the invitation again). */
  emailHelp?: string
}

/**
 * The form of a user, for «Nuevo usuario» and for the edit page: name, email and role, and the
 * location only when the role is housekeeping. One schema validates both.
 */
export function UserForm({
  formId,
  initialValues,
  onSubmit,
  serverError,
  savedRole,
  roleLockedReason,
  emailHelp,
}: UserFormProps) {
  const {
    register,
    handleSubmit,
    control,
    getValues,
    setValue,
    setError,
    formState: { errors },
  } = useForm<UserFormValues>({
    resolver: zodResolver(userFormSchema),
    defaultValues: initialValues,
  })
  const selectedRole = useWatch({ control, name: 'role' })
  const isHousekeeping = selectedRole === 'housekeeping'
  const roleChanged = savedRole !== undefined && selectedRole !== '' && selectedRole !== savedRole

  useEffect(() => {
    if (!(serverError instanceof ApiError)) return
    for (const field of SERVER_FIELDS) {
      const message = serverError.fieldMessage(field)
      if (message) setError(field, { type: 'server', message })
    }
    if (serverError.code === EMAIL_UNAVAILABLE_CODE && !serverError.fieldMessage('email')) {
      setError('email', { type: 'server', message: serverError.message })
    }
  }, [serverError, setError])

  const locations = useQuery({
    queryKey: usersQueryKeys.locations,
    queryFn: fetchLocations,
    enabled: isHousekeeping,
  })

  // The options arrive after the form: a select cannot show a value whose option is not there yet.
  useEffect(() => {
    if (locations.isSuccess) setValue('location_id', getValues('location_id'))
  }, [locations.isSuccess, getValues, setValue])

  function submit(values: UserFormValues) {
    const role = values.role as HotelRole
    onSubmit({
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
    <form
      id={formId}
      noValidate
      onSubmit={(event) => {
        void handleSubmit(submit)(event)
      }}
    >
      <FormField label="Nombre completo" error={errors.full_name?.message} required>
        <TextField autoComplete="off" {...register('full_name')} />
      </FormField>
      <FormField label="Correo electrónico" error={errors.email?.message} help={emailHelp} required>
        <TextField
          type="email"
          autoComplete="off"
          inputMode="email"
          autoCapitalize="none"
          spellCheck={false}
          {...register('email')}
        />
      </FormField>
      <FormField label="Rol" error={errors.role?.message} help={roleLockedReason} required>
        <Select
          options={ROLE_OPTIONS}
          placeholder="Selecciona un rol"
          disabled={roleLockedReason !== undefined}
          {...register('role')}
        />
      </FormField>
      {roleChanged && (
        <Notice icon={TriangleAlert} role="status">
          {SESSIONS_WILL_CLOSE_MESSAGE}. Volverá a iniciar sesión con sus nuevos permisos.
        </Notice>
      )}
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
  )
}
