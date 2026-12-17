export type ReceiptFormat = 'letter' | 'ticket'

export const RECEIPT_FORMAT_LABELS: Record<ReceiptFormat, string> = {
  letter: 'Carta',
  ticket: 'Ticket 80 mm',
}
