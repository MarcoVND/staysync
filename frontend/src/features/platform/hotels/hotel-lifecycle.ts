import type { HotelStatus } from '../../../shared/design-system'
import type { HotelStatusAction } from './hotels-api'

export const MAX_STATUS_REASON_LENGTH = 500

export interface StatusActionCopy {
  label: string
  title: string
  description: string
  confirmLabel: string
  reasonRequired: boolean
  done: string
  variant: 'primary' | 'secondary' | 'danger'
}

/** Same transitions as `ALLOWED_HOTEL_TRANSITIONS` in the backend: only valid actions are offered. */
const ACTIONS_BY_STATUS: Record<HotelStatus, HotelStatusAction[]> = {
  trial: ['suspender', 'cancelar'],
  active: ['suspender', 'cancelar'],
  suspended: ['reactivar', 'cancelar'],
  cancelled: [],
}

export const STATUS_ACTION_COPY: Record<HotelStatusAction, StatusActionCopy> = {
  suspender: {
    label: 'Suspender',
    title: 'Suspender el hotel',
    description:
      'Su personal deja de poder entrar al momento y las sesiones abiertas se cierran en 15 minutos como máximo. No se envían correos ni corren tareas programadas. Los datos se conservan y puedes reactivarlo después.',
    confirmLabel: 'Suspender hotel',
    reasonRequired: true,
    done: 'Hotel suspendido',
    variant: 'secondary',
  },
  reactivar: {
    label: 'Reactivar',
    title: 'Reactivar el hotel',
    description:
      'El personal del hotel vuelve a entrar con sus mismas cuentas y datos. El hotel queda activo.',
    confirmLabel: 'Reactivar hotel',
    reasonRequired: false,
    done: 'Hotel reactivado',
    variant: 'primary',
  },
  cancelar: {
    label: 'Cancelar hotel',
    title: 'Cancelar el hotel',
    description:
      'El hotel deja de operar para siempre: nadie de su personal vuelve a entrar y no se puede reactivar. Sus datos se conservan.',
    confirmLabel: 'Cancelar hotel',
    reasonRequired: true,
    done: 'Hotel cancelado',
    variant: 'danger',
  },
}

export function statusActions(status: HotelStatus): HotelStatusAction[] {
  return ACTIONS_BY_STATUS[status]
}
