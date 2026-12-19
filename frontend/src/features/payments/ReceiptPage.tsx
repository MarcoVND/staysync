import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, Mail, Printer } from 'lucide-react'
import { useState } from 'react'
import { Link, useParams } from 'react-router'

import { ApiError } from '../../shared/api'
import { hotelSessionStore, useSession } from '../../shared/auth'
import { Button, PageHeader, PageState, Select, useToast } from '../../shared/design-system'
import { reservationPath } from '../availability/new-reservation-path'
import {
  fetchReceipt,
  markReceiptPrinted,
  paymentQueryKeys,
  sendReceiptByEmail,
  type ReceiptRecord,
} from './payments-api'
import { RECEIPT_FORMAT_LABELS, type ReceiptFormat } from './receipt-format'
import { ReceiptDocument } from './ReceiptDocument'
import styles from './ReceiptPage.module.css'

const FORMAT_OPTIONS = (Object.keys(RECEIPT_FORMAT_LABELS) as ReceiptFormat[]).map((format) => ({
  value: format,
  label: RECEIPT_FORMAT_LABELS[format],
}))

export const NO_EMAIL_HELP = 'El huésped no tiene correo registrado: entrega el comprobante impreso.'

/** `/comprobantes/:id`: the receipt, ready to print on letter or 80 mm paper, or to send by email. */
export function Component() {
  const { id } = useParams()
  const paymentId = Number(id)
  const queryClient = useQueryClient()
  const { notify } = useToast()
  const session = useSession(hotelSessionStore)
  const timeZone = session?.user.hotel_timezone ?? 'America/Mexico_City'
  const [format, setFormat] = useState<ReceiptFormat>('letter')

  const validId = Number.isInteger(paymentId) && paymentId > 0

  const receipt = useQuery({
    queryKey: paymentQueryKeys.receipt(paymentId),
    queryFn: () => fetchReceipt(paymentId),
    enabled: validId,
  })

  const printed = useMutation({
    mutationFn: () => markReceiptPrinted(paymentId),
    onSuccess: (updated) => {
      queryClient.setQueryData<ReceiptRecord>(paymentQueryKeys.receipt(paymentId), updated)
    },
  })

  const sending = useMutation({
    mutationFn: () => sendReceiptByEmail(paymentId),
    onSuccess: ({ recipient_email: recipient }) => {
      notify({
        title: 'Comprobante enviado',
        description: `Saldrá al correo ${recipient} en unos momentos.`,
        tone: 'success',
      })
    },
    onError: (error) => {
      notify({
        title: 'No se pudo enviar el comprobante',
        description:
          error instanceof ApiError && error.status === 422
            ? (error.fieldMessage('email') ?? 'El huésped no tiene correo registrado.')
            : 'Revisa tu conexión e inténtalo de nuevo.',
        tone: 'danger',
      })
    },
  })

  function print() {
    window.print()
    printed.mutate()
  }

  const data = receipt.data
  const hasEmail = data?.guest_email != null && data.guest_email !== ''

  return (
    <>
      <div className={styles.screenOnly}>
        <PageHeader
          title={data ? `Comprobante ${data.receipt_number}` : 'Comprobante'}
          description={data ? `Reservación ${data.folio}` : undefined}
          actions={
            data && (
              <Link to={reservationPath(data.reservation_id)} className={styles.back}>
                <ArrowLeft size={16} aria-hidden="true" /> Ver reservación
              </Link>
            )
          }
        />
        {data && (
          <div className={styles.toolbar}>
            <div className={styles.formatPicker}>
              <label htmlFor="receipt-format">Tamaño de impresión</label>
              <Select
                id="receipt-format"
                options={FORMAT_OPTIONS}
                value={format}
                onChange={(event) => {
                  setFormat(event.target.value as ReceiptFormat)
                }}
              />
            </div>
            <Button icon={Printer} onClick={print}>
              Imprimir
            </Button>
            <Button requiresConnection
              variant="secondary"
              icon={Mail}
              disabled={!hasEmail}
              loading={sending.isPending}
              onClick={() => {
                sending.mutate()
              }}
            >
              Enviar por correo
            </Button>
          </div>
        )}
        {data && !hasEmail && <p className={styles.help}>{NO_EMAIL_HELP}</p>}
        {data?.printed_at && (
          <p className={styles.help}>Este comprobante ya se imprimió.</p>
        )}
      </div>
      <PageState
        isLoading={validId && receipt.isPending}
        isError={!validId || receipt.isError}
        errorMessage="No se encontró el comprobante."
        onRetry={() => void receipt.refetch()}
      >
        {data && <ReceiptDocument receipt={data} format={format} timeZone={timeZone} />}
      </PageState>
    </>
  )
}
