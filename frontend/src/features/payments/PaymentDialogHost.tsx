import { useState } from 'react'

import { PaymentDialog, type PaymentDialogProps } from './PaymentDialog'

/** Test host: the dialog of reservation 44, open from the start, closable like in the app. */
export function PaymentDialogHost(props: Partial<PaymentDialogProps>) {
  const [open, setOpen] = useState(true)
  return (
    <PaymentDialog
      open={open}
      onOpenChange={setOpen}
      reservation={{ id: 44, folio: 'R-000044' }}
      initialConcept="deposit"
      {...props}
    />
  )
}
