import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, Building2 } from 'lucide-react'
import { useState } from 'react'
import { Controller, useForm } from 'react-hook-form'
import { Link, useNavigate } from 'react-router'

import { ApiError } from '../../../shared/api'
import {
  Button,
  Card,
  CardHeader,
  FormField,
  Modal,
  PageHeader,
  Select,
  TextField,
  useToast,
} from '../../../shared/design-system'
import { TimeZonePicker } from '../../policies/TimeZonePicker'
import { createPlatformHotel, platformHotelsQueryKeys } from './hotels-api'
import {
  DEFAULT_EXTRA_CHARGES,
  DEFAULT_POLICIES,
  EMPTY_NEW_HOTEL,
  INITIAL_STATUS_OPTIONS,
  NEW_HOTEL_FIELDS,
  newHotelInput,
  newHotelSchema,
  suggestSlug,
  type NewHotelFormOutput,
  type NewHotelFormValues,
} from './new-hotel-schema'
import styles from './PlatformHotels.module.css'

const HOTELS_PATH = '/admin/hoteles'

/** `/admin/hoteles/nuevo`: a super admin creates a hotel and invites its first manager (HU-38). */
export function Component() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { notify } = useToast()
  const [review, setReview] = useState<NewHotelFormOutput | null>(null)
  // The identifier follows the name until someone types it by hand.
  const [slugEdited, setSlugEdited] = useState(false)
  const {
    register,
    control,
    handleSubmit,
    setValue,
    setError,
    trigger,
    formState: { errors },
  } = useForm<NewHotelFormValues, unknown, NewHotelFormOutput>({
    resolver: zodResolver(newHotelSchema),
    defaultValues: EMPTY_NEW_HOTEL,
  })

  const creation = useMutation({
    mutationFn: (values: NewHotelFormOutput) => createPlatformHotel(newHotelInput(values)),
    onSuccess: async (hotel, values) => {
      notify({ title: `Invitación enviada a ${values.manager_email}`, tone: 'success' })
      await queryClient.invalidateQueries({ queryKey: platformHotelsQueryKeys.all })
      void navigate(`${HOTELS_PATH}/${hotel.id}`)
    },
    onError: (error) => {
      setReview(null)
      if (error instanceof ApiError) {
        const fields = NEW_HOTEL_FIELDS.filter((field) => error.fieldMessage(field))
        for (const field of fields) {
          setError(field, { type: 'server', message: error.fieldMessage(field) }, { shouldFocus: true })
        }
        if (fields.length > 0) return
      }
      notify({
        title: 'No se pudo crear el hotel',
        description: 'No se guardó nada. Revisa tu conexión e inténtalo de nuevo.',
        tone: 'danger',
      })
    },
  })

  const nameField = register('name', {
    onChange: (event: { target: { value: string } }) => {
      if (!slugEdited) setValue('slug', suggestSlug(event.target.value), { shouldValidate: true })
    },
  })
  const slugField = register('slug', {
    onChange: () => {
      setSlugEdited(true)
      void trigger('slug') // the format is checked while typing
    },
  })

  return (
    <>
      <Link to={HOTELS_PATH} className={styles.back}>
        <ArrowLeft size={16} aria-hidden="true" />
        Volver a hoteles
      </Link>
      <PageHeader
        title="Nuevo hotel"
        description="Da de alta un hotel cliente e invita a su primer gerente. Se crea todo junto o nada."
      />
      <form
        noValidate
        className={styles.sections}
        onSubmit={(event) => {
          void handleSubmit(setReview)(event)
        }}
      >
        <Card>
          <CardHeader title="Hotel" />
          <div className={styles.form}>
            <FormField label="Nombre" error={errors.name?.message} required>
              <TextField autoComplete="organization" {...nameField} />
            </FormField>
            <FormField
              label="Identificador"
              help="Va en la dirección del hotel y no se puede cambiar después. Solo minúsculas, números y guiones."
              error={errors.slug?.message}
              required
            >
              <TextField autoComplete="off" spellCheck={false} {...slugField} />
            </FormField>
            <FormField label="Estado inicial" error={errors.status?.message} required>
              <Select options={INITIAL_STATUS_OPTIONS} {...register('status')} />
            </FormField>
            <Controller
              control={control}
              name="timezone"
              render={({ field }) => (
                <TimeZonePicker value={field.value} onChange={field.onChange} error={errors.timezone?.message} />
              )}
            />
            <FormField label="Correo de contacto" error={errors.contact_email?.message}>
              <TextField type="email" autoComplete="email" {...register('contact_email')} />
            </FormField>
            <FormField label="Teléfono de contacto" error={errors.contact_phone?.message}>
              <TextField type="tel" autoComplete="tel" {...register('contact_phone')} />
            </FormField>
          </div>
        </Card>
        <Card>
          <CardHeader
            title="Primer gerente"
            description="Le enviaremos un enlace para que defina su contraseña."
          />
          <div className={styles.form}>
            <FormField label="Nombre completo" error={errors.manager_full_name?.message} required>
              <TextField autoComplete="off" {...register('manager_full_name')} />
            </FormField>
            <FormField label="Correo electrónico" error={errors.manager_email?.message} required>
              <TextField type="email" autoComplete="off" {...register('manager_email')} />
            </FormField>
          </div>
        </Card>
        <div className={styles.formActions}>
          <Button type="submit" icon={Building2}>
            Revisar el alta
          </Button>
        </div>
      </form>
      <Modal
        open={review !== null}
        onOpenChange={(open) => {
          if (!open && !creation.isPending) setReview(null)
        }}
        title="Revisa el alta"
        description="Así quedará el hotel. Puedes cambiar sus políticas y cargos después, desde su configuración."
        footer={
          <>
            <Button
              variant="secondary"
              disabled={creation.isPending}
              onClick={() => {
                setReview(null)
              }}
            >
              Corregir datos
            </Button>
            <Button
              requiresConnection
              loading={creation.isPending}
              onClick={() => {
                if (review) creation.mutate(review)
              }}
            >
              Crear hotel
            </Button>
          </>
        }
      >
        {review && <ReviewSummary values={review} />}
      </Modal>
    </>
  )
}

function ReviewSummary({ values }: { values: NewHotelFormOutput }) {
  const status = INITIAL_STATUS_OPTIONS.find((option) => option.value === values.status)?.label ?? values.status
  const hotelRows: [string, string][] = [
    ['Hotel', values.name],
    ['Identificador', values.slug],
    ['Estado inicial', status],
    ['Zona horaria', values.timezone],
    ['Gerente', `${values.manager_full_name} (${values.manager_email})`],
  ]
  return (
    <div className={styles.summary}>
      <SummaryList title="Datos" rows={hotelRows} />
      <SummaryList title="Políticas por defecto" rows={DEFAULT_POLICIES} />
      <section>
        <h3 className={styles.summaryTitle}>Cargos extra iniciales</h3>
        <p className={styles.listMeta}>{DEFAULT_EXTRA_CHARGES.join(', ')} (con monto sugerido en $0).</p>
      </section>
    </div>
  )
}

function SummaryList({ title, rows }: { title: string; rows: readonly (readonly [string, string])[] }) {
  return (
    <section>
      <h3 className={styles.summaryTitle}>{title}</h3>
      <dl className={styles.details}>
        {rows.map(([label, value]) => (
          <div key={label} className={styles.detail}>
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
    </section>
  )
}
