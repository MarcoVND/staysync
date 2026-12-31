import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { z } from 'zod'

import { ApiError } from '../../../shared/api'
import { Button, FormField, Modal, TextField, useToast } from '../../../shared/design-system'
import { invitePlatformHotelManager, platformHotelsQueryKeys, type PlatformHotelDetail } from './hotels-api'
import styles from './PlatformHotels.module.css'

const FORM_ID = 'invite-manager-form'
const FIELDS = ['full_name', 'email'] as const

const inviteSchema = z.object({
  full_name: z
    .string()
    .trim()
    .min(1, 'Escribe el nombre del gerente')
    .max(120, 'El nombre es demasiado largo'),
  email: z
    .string()
    .trim()
    .min(1, 'Escribe el correo del gerente')
    .max(160, 'El correo es demasiado largo')
    .pipe(z.email('Escribe un correo válido, por ejemplo nombre@hotel.mx')),
})
type InviteValues = z.input<typeof inviteSchema>
type InviteOutput = z.output<typeof inviteSchema>

interface InviteManagerDialogProps {
  hotel: PlatformHotelDetail
  open: boolean
  onOpenChange: (open: boolean) => void
}

/** Invites another manager to the hotel (HU-41, super admin): they get a link to define their password. */
export function InviteManagerDialog({ hotel, open, onOpenChange }: InviteManagerDialogProps) {
  return open ? <InviteForm hotel={hotel} onClose={() => onOpenChange(false)} /> : null
}

function InviteForm({ hotel, onClose }: { hotel: PlatformHotelDetail; onClose: () => void }) {
  const queryClient = useQueryClient()
  const { notify } = useToast()
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors },
  } = useForm<InviteValues, unknown, InviteOutput>({
    resolver: zodResolver(inviteSchema),
    defaultValues: { full_name: '', email: '' },
  })

  const invitation = useMutation({
    mutationFn: (values: InviteOutput) => invitePlatformHotelManager(hotel.id, values),
    onSuccess: async (saved, values) => {
      notify({ title: `Invitación enviada a ${values.email}`, tone: 'success' })
      queryClient.setQueryData(platformHotelsQueryKeys.detail(hotel.id), saved)
      onClose()
      await queryClient.invalidateQueries({ queryKey: platformHotelsQueryKeys.all })
    },
    onError: (error) => {
      if (error instanceof ApiError) {
        const fields = FIELDS.filter((field) => error.fieldMessage(field))
        for (const field of fields) {
          setError(field, { type: 'server', message: error.fieldMessage(field) }, { shouldFocus: true })
        }
        if (fields.length > 0) return
        if (error.status === 409) {
          notify({ title: 'No se pudo invitar al gerente', description: error.message, tone: 'danger' })
          return
        }
      }
      notify({
        title: 'No se pudo invitar al gerente',
        description: 'Revisa tu conexión e inténtalo de nuevo.',
        tone: 'danger',
      })
    },
  })

  return (
    <Modal
      open
      onOpenChange={(next) => {
        if (!next && !invitation.isPending) onClose()
      }}
      title="Invitar gerente"
      description={`Le enviaremos un enlace para que defina su contraseña y entre a ${hotel.name}. Nadie de StaySync ve ni define su contraseña.`}
      footer={
        <>
          <Button variant="secondary" disabled={invitation.isPending} onClick={onClose}>
            Volver
          </Button>
          <Button type="submit" form={FORM_ID} requiresConnection loading={invitation.isPending}>
            Enviar invitación
          </Button>
        </>
      }
    >
      <form
        id={FORM_ID}
        noValidate
        className={styles.form}
        onSubmit={(event) => {
          void handleSubmit((values) => {
            invitation.mutate(values)
          })(event)
        }}
      >
        <FormField label="Nombre completo" error={errors.full_name?.message} required>
          <TextField autoComplete="off" {...register('full_name')} />
        </FormField>
        <FormField label="Correo electrónico" error={errors.email?.message} required>
          <TextField type="email" autoComplete="off" {...register('email')} />
        </FormField>
      </form>
    </Modal>
  )
}
