import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { ApiError } from '../../shared/api'
import {
  Button,
  FormField,
  Modal,
  Select,
  TextField,
  useToast,
} from '../../shared/design-system'
import { moneyRule } from '../../shared/forms/field-rules'
import { formatMxn } from '../../shared/format'
import { extraChargesQueryKeys, fetchActiveExtraCharges } from '../extra-charges/extra-charges-api'
import { toCents } from '../payments/payment-lines'
import { addReservationCharge, type AddChargeInput } from './reservation-charges-api'
import { reservationQueryKeys, type ReservationDetail } from './reservations-api'
import closingStyles from './ClosingDialog.module.css'
import styles from './AddChargeDialog.module.css'

const FORM_ID = 'add-charge-form'
const OTHER = 'other'
const WHOLE_STAY = ''
const MAX_DESCRIPTION_LENGTH = 255
const MAX_QUANTITY = 32767
const GENERIC_ERROR = 'No pudimos agregar el cargo. Inténtalo de nuevo.'
const SERVER_FIELDS = [
  'extra_charge_type_id',
  'description',
  'reservation_room_id',
  'quantity',
  'unit_amount',
] as const

type Field = (typeof SERVER_FIELDS)[number]
type FieldErrors = Partial<Record<Field, string>>

const AMOUNT_RULE = moneyRule('Escribe el monto', 'El monto no puede ser negativo')

export interface AddChargeDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  reservation: Pick<ReservationDetail, 'id' | 'folio' | 'rooms'>
}

/**
 * «Agregar cargo» (HU-19): a catalog charge, with its suggested amount prefilled and adjustable, or
 * «Otro» with a description; optionally for one room of the reservation. The subtotal is live and
 * the account refreshes when the charge is saved.
 */
export function AddChargeDialog(props: AddChargeDialogProps) {
  // Mounted only while open, so every opening starts from a clean form.
  return props.open ? <AddChargeDialogContent {...props} /> : null
}

function AddChargeDialogContent({ onOpenChange, reservation }: AddChargeDialogProps) {
  const queryClient = useQueryClient()
  const { notify } = useToast()
  const catalog = useQuery({
    queryKey: extraChargesQueryKeys.active,
    queryFn: fetchActiveExtraCharges,
  })
  const [chargeChoice, setChargeChoice] = useState('')
  const [roomChoice, setRoomChoice] = useState(WHOLE_STAY)
  const [description, setDescription] = useState('')
  const [quantity, setQuantity] = useState('1')
  const [unitAmount, setUnitAmount] = useState('')
  const [errors, setErrors] = useState<FieldErrors>({})
  const [failure, setFailure] = useState<string>()

  const isOther = chargeChoice === OTHER
  const activeRooms = reservation.rooms.filter((room) => room.released_at === null)
  const chargeOptions = [
    ...(catalog.data ?? []).map((charge) => ({ value: String(charge.id), label: charge.name })),
    { value: OTHER, label: 'Otro' },
  ]
  const roomOptions = [
    { value: WHOLE_STAY, label: 'Toda la estancia' },
    ...activeRooms.map((room) => ({
      value: String(room.id),
      label: `${room.room_code} · ${room.room_type_name}`,
    })),
  ]

  const quantityValue = /^\d+$/.test(quantity.trim()) ? Number(quantity.trim()) : null
  const amountCents = toCents(unitAmount)
  const subtotalCents =
    quantityValue !== null && quantityValue > 0 && amountCents !== null
      ? quantityValue * amountCents
      : null

  function chooseCharge(value: string) {
    setChargeChoice(value)
    setErrors((current) => ({ ...current, extra_charge_type_id: undefined }))
    const chosen = (catalog.data ?? []).find((charge) => String(charge.id) === value)
    // The suggested amount is only a suggestion: it prefills the amount, which stays editable.
    setUnitAmount(chosen ? chosen.suggested_amount : '')
  }

  const add = useMutation({
    mutationFn: (input: AddChargeInput) => addReservationCharge(reservation.id, input),
    onSuccess: async (charge) => {
      onOpenChange(false)
      notify({
        title: `Se agregó el cargo «${charge.description}»`,
        description: `Subtotal ${formatMxn(charge.subtotal)} en la reservación ${reservation.folio}.`,
        tone: 'success',
      })
      // The detail carries the account (totals and balance) and the charges tab lists the new one.
      await queryClient.invalidateQueries({ queryKey: reservationQueryKeys.all })
    },
    onError: (error) => {
      if (error instanceof ApiError) {
        const fromServer: FieldErrors = {}
        for (const field of SERVER_FIELDS) {
          const message = error.fieldMessage(field)
          if (message) fromServer[field] = message
        }
        if (Object.keys(fromServer).length > 0) {
          setErrors(fromServer)
          return
        }
        setFailure(error.message)
        // The status changed under us (another user): show the current one.
        void queryClient.invalidateQueries({ queryKey: reservationQueryKeys.all })
        return
      }
      setFailure(GENERIC_ERROR)
    },
  })

  function validate(): FieldErrors {
    const found: FieldErrors = {}
    if (chargeChoice === '') found.extra_charge_type_id = 'Elige un cargo del catálogo u «Otro»'
    if (isOther && description.trim() === '') found.description = 'Captura la descripción del cargo'
    else if (description.trim().length > MAX_DESCRIPTION_LENGTH)
      found.description = `La descripción admite máximo ${String(MAX_DESCRIPTION_LENGTH)} caracteres`
    if (quantityValue === null || quantityValue <= 0)
      found.quantity = 'La cantidad debe ser mayor que 0'
    else if (quantityValue > MAX_QUANTITY) found.quantity = `La cantidad admite máximo ${String(MAX_QUANTITY)}`
    const amountMessage = AMOUNT_RULE(unitAmount.trim())
    if (amountMessage) found.unit_amount = amountMessage
    return found
  }

  function submit() {
    setFailure(undefined)
    const found = validate()
    setErrors(found)
    if (Object.keys(found).length > 0 || quantityValue === null) return
    add.mutate({
      ...(isOther ? { description: description.trim() } : { extra_charge_type_id: Number(chargeChoice) }),
      ...(roomChoice === WHOLE_STAY ? {} : { reservation_room_id: Number(roomChoice) }),
      quantity: quantityValue,
      unit_amount: unitAmount.trim(),
    })
  }

  return (
    <Modal
      open
      onOpenChange={onOpenChange}
      title="Agregar cargo"
      description={`Reservación ${reservation.folio}. El cargo se cobra completo en el check-out.`}
      footer={
        <div className={closingStyles.footer}>
          <Button
            variant="ghost"
            onClick={() => {
              onOpenChange(false)
            }}
          >
            Cancelar
          </Button>
          <Button type="submit" form={FORM_ID} loading={add.isPending}>
            Agregar cargo
          </Button>
        </div>
      }
    >
      <form
        id={FORM_ID}
        noValidate
        className={closingStyles.body}
        onSubmit={(event) => {
          event.preventDefault()
          submit()
        }}
      >
        <FormField label="Habitación (opcional)" error={errors.reservation_room_id}>
          <Select
            options={roomOptions}
            value={roomChoice}
            onChange={(event) => {
              setRoomChoice(event.target.value)
            }}
          />
        </FormField>
        <FormField label="Cargo" required error={errors.extra_charge_type_id}>
          <Select
            options={chargeOptions}
            placeholder="Selecciona un cargo"
            value={chargeChoice}
            onChange={(event) => {
              chooseCharge(event.target.value)
            }}
          />
        </FormField>
        {isOther && (
          <FormField label="Descripción" required error={errors.description}>
            <TextField
              maxLength={MAX_DESCRIPTION_LENGTH}
              value={description}
              onChange={(event) => {
                setDescription(event.target.value)
              }}
            />
          </FormField>
        )}
        <div className={styles.row}>
          <FormField label="Cantidad" required error={errors.quantity}>
            <TextField
              inputMode="numeric"
              value={quantity}
              onChange={(event) => {
                setQuantity(event.target.value)
              }}
            />
          </FormField>
          <FormField
            label="Monto unitario"
            required
            error={errors.unit_amount}
            help={isOther ? undefined : 'Es el monto sugerido del catálogo: puedes ajustarlo.'}
          >
            <TextField
              inputMode="decimal"
              value={unitAmount}
              onChange={(event) => {
                setUnitAmount(event.target.value)
              }}
            />
          </FormField>
        </div>
        <p className={styles.subtotal} aria-live="polite">
          <span>Subtotal</span>
          <strong>{subtotalCents === null ? '—' : formatMxn(subtotalCents / 100)}</strong>
        </p>
        {failure && (
          <p role="alert" className={closingStyles.error}>
            {failure}
          </p>
        )}
      </form>
    </Modal>
  )
}
