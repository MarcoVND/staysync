import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { z } from 'zod'

import { ApiError } from '../../shared/api'
import { Button, FormField, Modal, Textarea } from '../../shared/design-system'
import { MAX_TEXT_LENGTH, TOO_LONG_MESSAGE } from './failure-form-schema'
import type { MaintenanceReport } from './maintenance-api'
import { useCloseReport } from './use-maintenance'

const FORM_ID = 'close-report-form'
const schema = z.object({
  resolution_notes: z
    .string()
    .trim()
    .min(1, 'Escribe cómo se resolvió.')
    .max(MAX_TEXT_LENGTH, TOO_LONG_MESSAGE),
})

export interface CloseReportDialogProps {
  report: MaintenanceReport
  open: boolean
  onClose: () => void
}

/** «Cerrar reporte»: how it was solved, and what will happen to the room. */
export function CloseReportDialog({ report, open, onClose }: CloseReportDialogProps) {
  const closing = useCloseReport(report.id)
  const {
    register,
    handleSubmit,
    reset,
    setError,
    formState: { errors },
  } = useForm<z.infer<typeof schema>>({
    resolver: zodResolver(schema),
    defaultValues: { resolution_notes: '' },
  })

  function dismiss() {
    reset()
    onClose()
  }

  return (
    <Modal
      open={open}
      onOpenChange={(next) => {
        if (!next) dismiss()
      }}
      title="Cerrar reporte"
      description={
        report.blocks_room
          ? `La habitación ${report.room.code} saldrá de Fuera de servicio si ningún otro reporte abierto la bloquea.`
          : `Falla de la habitación ${report.room.code}.`
      }
      footer={
        <>
          <Button variant="secondary" onClick={dismiss}>
            Cancelar
          </Button>
          <Button type="submit" form={FORM_ID} loading={closing.isPending}>
            Cerrar reporte
          </Button>
        </>
      }
    >
      <form
        id={FORM_ID}
        noValidate
        onSubmit={(event) => {
          void handleSubmit(({ resolution_notes: notes }) => {
            closing.mutate(notes, {
              onSuccess: dismiss,
              onError: (error) => {
                if (!(error instanceof ApiError)) return
                const message = error.fieldMessage('resolution_notes')
                if (message) setError('resolution_notes', { type: 'server', message })
                // Somebody closed it first: the toast explains it and there is nothing left to do here.
                else if (error.status === 409) dismiss()
              },
            })
          })(event)
        }}
      >
        <FormField label="¿Cómo se resolvió?" error={errors.resolution_notes?.message} required>
          <Textarea rows={4} {...register('resolution_notes')} />
        </FormField>
      </form>
    </Modal>
  )
}
