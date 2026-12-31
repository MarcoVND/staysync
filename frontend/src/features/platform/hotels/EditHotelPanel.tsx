import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useEffect } from 'react'
import { useForm } from 'react-hook-form'

import { ApiError } from '../../../shared/api'
import { Button, FormField, SidePanel, TextField, useToast } from '../../../shared/design-system'
import {
  formValuesToInput,
  HOTEL_FORM_FIELDS,
  hotelFormSchema,
  hotelToFormValues,
  type HotelFormOutput,
  type HotelFormValues,
} from './hotel-form-schema'
import { platformHotelsQueryKeys, updatePlatformHotel, type PlatformHotelDetail } from './hotels-api'
import styles from './PlatformHotels.module.css'

const FORM_ID = 'edit-hotel-form'
export const HOTEL_UPDATED_MESSAGE = 'Datos del hotel guardados'

interface EditHotelPanelProps {
  hotel: PlatformHotelDetail
  open: boolean
  onOpenChange: (open: boolean) => void
}

function isFieldError(error: unknown): boolean {
  return error instanceof ApiError && HOTEL_FORM_FIELDS.some((field) => error.fieldMessage(field))
}

/** Name and contact of a hotel (super admin only). The identifier is shown, but it cannot change. */
export function EditHotelPanel({ hotel, open, onOpenChange }: EditHotelPanelProps) {
  const queryClient = useQueryClient()
  const { notify } = useToast()
  const edition = useMutation({
    mutationFn: (values: HotelFormOutput) => updatePlatformHotel(hotel.id, formValuesToInput(values)),
    onSuccess: async (saved) => {
      notify({ title: HOTEL_UPDATED_MESSAGE, tone: 'success' })
      queryClient.setQueryData(platformHotelsQueryKeys.detail(hotel.id), saved)
      onOpenChange(false)
      await queryClient.invalidateQueries({
        queryKey: platformHotelsQueryKeys.all,
      })
    },
    onError: (error) => {
      if (isFieldError(error)) return
      notify({
        title: 'No se pudieron guardar los cambios',
        description: 'Revisa tu conexión e inténtalo de nuevo.',
        tone: 'danger',
      })
    },
  })

  return (
    <SidePanel
      open={open}
      onOpenChange={(next) => {
        if (!next) edition.reset()
        onOpenChange(next)
      }}
      title="Editar hotel"
      description={`El identificador «${hotel.slug}» no cambia después del alta.`}
      footer={
        <Button type="submit" form={FORM_ID} requiresConnection loading={edition.isPending}>
          Guardar cambios
        </Button>
      }
    >
      {/* Mounted only while open, so it always starts from the saved values. */}
      {open && (
        <HotelForm
          hotel={hotel}
          serverError={edition.error}
          onSubmit={(values) => {
            edition.mutate(values)
          }}
        />
      )}
    </SidePanel>
  )
}

interface HotelFormProps {
  hotel: PlatformHotelDetail
  serverError: unknown
  onSubmit: (values: HotelFormOutput) => void
}

function HotelForm({ hotel, serverError, onSubmit }: HotelFormProps) {
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors },
  } = useForm<HotelFormValues, unknown, HotelFormOutput>({
    resolver: zodResolver(hotelFormSchema),
    defaultValues: hotelToFormValues(hotel),
  })

  useEffect(() => {
    if (!(serverError instanceof ApiError)) return
    for (const field of HOTEL_FORM_FIELDS) {
      const message = serverError.fieldMessage(field)
      if (message) setError(field, { type: 'server', message }, { shouldFocus: true })
    }
  }, [serverError, setError])

  return (
    <form
      id={FORM_ID}
      noValidate
      className={styles.form}
      onSubmit={(event) => {
        void handleSubmit(onSubmit)(event)
      }}
    >
      <FormField label="Nombre" error={errors.name?.message} required>
        <TextField autoComplete="organization" {...register('name')} />
      </FormField>
      <FormField label="Correo de contacto" error={errors.contact_email?.message}>
        <TextField type="email" autoComplete="email" {...register('contact_email')} />
      </FormField>
      <FormField label="Teléfono de contacto" error={errors.contact_phone?.message}>
        <TextField type="tel" autoComplete="tel" {...register('contact_phone')} />
      </FormField>
    </form>
  )
}
