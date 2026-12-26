import { zodResolver } from '@hookform/resolvers/zod'
import { BedDouble, TriangleAlert } from 'lucide-react'
import { useState } from 'react'
import { useForm, useWatch } from 'react-hook-form'
import { useNavigate, useSearchParams } from 'react-router'

import { ApiError } from '../../shared/api'
import { hotelSessionStore, useCan, useSession } from '../../shared/auth'
import {
  Button,
  FormField,
  PageHeader,
  PageState,
  Select,
  Switch,
  Textarea,
  useToast,
} from '../../shared/design-system'
import { Notice } from '../../shared/standalone'
import { failureFormSchema, type FailureFormValues } from './failure-form-schema'
import type { MaintenanceReport, ReportableRoom } from './maintenance-api'
import { maintenanceReportPath, ROOM_PARAM } from './maintenance-paths'
import { PhotoField } from './PhotoField'
import { isNotFound, useReportableRooms, useReportFailure } from './use-maintenance'
import styles from './Maintenance.module.css'

const MY_TASKS_PATH = '/mis-tareas'

/**
 * `/reportar-falla`: a failure of a room, made for a phone (HU-28). The room comes chosen from a task
 * (`?habitacion=`); the cleaning staff only has the rooms of their location. When it is sent, the cleaning
 * staff goes back to their tasks and the front desk to the report.
 */
export function Component() {
  const session = useSession(hotelSessionStore)
  const can = useCan()
  const navigate = useNavigate()
  const { notify } = useToast()
  const [searchParams] = useSearchParams()
  const isFrontDesk = can('front_desk')
  const rooms = useReportableRooms(isFrontDesk ? null : (session?.user.location_id ?? null))

  function handleSent(report: MaintenanceReport) {
    notify({
      title: 'Falla reportada',
      description: report.blocks_room
        ? `La habitación ${report.room.code} quedó Fuera de servicio.`
        : `Avisamos al gerente de la falla en la habitación ${report.room.code}.`,
      tone: 'success',
    })
    void navigate(isFrontDesk ? maintenanceReportPath(report.id) : MY_TASKS_PATH)
  }

  return (
    <>
      <PageHeader
        title="Reportar falla"
        description="Cuéntanos qué encontraste para que se repare."
      />
      <PageState
        isLoading={rooms.isPending}
        isError={rooms.isError && rooms.data === undefined}
        errorMessage="No pudimos cargar las habitaciones. Inténtalo de nuevo."
        onRetry={() => void rooms.refetch()}
        isEmpty={rooms.data?.length === 0}
        empty={{
          icon: BedDouble,
          title: 'No hay habitaciones',
          description: 'No hay habitaciones activas en las que puedas reportar una falla.',
        }}
      >
        {rooms.data && (
          <FailureForm
            rooms={rooms.data}
            initialRoomId={searchParams.get(ROOM_PARAM) ?? ''}
            showLocation={isFrontDesk}
            onSent={handleSent}
          />
        )}
      </PageState>
    </>
  )
}

interface FailureFormProps {
  rooms: readonly ReportableRoom[]
  initialRoomId: string
  showLocation: boolean
  onSent: (report: MaintenanceReport) => void
}

function FailureForm({ rooms, initialRoomId, showLocation, onSent }: FailureFormProps) {
  const [photo, setPhoto] = useState<File | null>(null)
  const [photoError, setPhotoError] = useState<string>()
  const [failure, setFailure] = useState<string>()
  const sending = useReportFailure()
  const {
    register,
    control,
    handleSubmit,
    setError,
    formState: { errors },
  } = useForm<FailureFormValues>({
    resolver: zodResolver(failureFormSchema),
    defaultValues: {
      room_id: rooms.some((room) => String(room.id) === initialRoomId) ? initialRoomId : '',
      description: '',
      blocks_room: false,
    },
  })
  const blocksRoom = useWatch({ control, name: 'blocks_room' })

  /** The messages of the API go next to their field; the rest, above the button. */
  function showError(error: Error) {
    let shown = false
    if (error instanceof ApiError) {
      for (const field of ['room_id', 'description', 'blocks_room'] as const) {
        const message = error.fieldMessage(field)
        if (message) {
          setError(field, { type: 'server', message })
          shown = true
        }
      }
      const aboutPhoto = error.fieldMessage('photo')
      if (aboutPhoto) {
        setPhotoError(aboutPhoto)
        shown = true
      }
    }
    if (shown) return
    setFailure(
      isNotFound(error)
        ? 'Esa habitación no existe o no es de tu locación. Elige otra.'
        : 'No se pudo enviar el reporte. Inténtalo de nuevo en unos momentos.',
    )
  }

  function submit(values: FailureFormValues) {
    setFailure(undefined)
    setPhotoError(undefined)
    sending.mutate(
      {
        roomId: Number(values.room_id),
        description: values.description,
        blocksRoom: values.blocks_room,
        photo,
      },
      { onSuccess: onSent, onError: showError },
    )
  }

  return (
    <form
      className={styles.form}
      noValidate
      aria-label="Reporte de falla"
      onSubmit={(event) => {
        void handleSubmit(submit)(event)
      }}
    >
      <FormField label="Habitación" error={errors.room_id?.message} required>
        <Select
          placeholder="Elige la habitación"
          options={rooms.map((room) => ({
            value: String(room.id),
            label: showLocation ? `${room.code} · ${room.location.name}` : room.code,
          }))}
          {...register('room_id')}
        />
      </FormField>
      <FormField
        label="¿Qué falla?"
        help="Por ejemplo: la regadera gotea y no cierra."
        error={errors.description?.message}
        required
      >
        <Textarea rows={4} {...register('description')} />
      </FormField>
      <PhotoField
        photo={photo}
        disabled={sending.isPending}
        error={photoError}
        onChange={(next) => {
          setPhoto(next)
          setPhotoError(undefined)
        }}
      />
      <Switch
        label="La habitación no se puede usar"
        className={styles.switch}
        {...register('blocks_room')}
      />
      {blocksRoom && (
        <Notice icon={TriangleAlert} tone="warning">
          La habitación pasará a Fuera de servicio y no se podrá reservar hasta que el gerente cierre el
          reporte.
        </Notice>
      )}
      {failure && (
        <Notice icon={TriangleAlert} tone="danger">
          {failure}
        </Notice>
      )}
      {sending.isPending && photo && (
        <p role="status" className={styles.muted}>
          Subiendo la foto…
        </p>
      )}
      <Button type="submit" size="lg" fullWidth loading={sending.isPending}>
        Enviar reporte
      </Button>
    </form>
  )
}
