import {
  EMAIL_STATUS_APPEARANCE,
  HOTEL_STATUS_APPEARANCE,
  MAINTENANCE_STATUS_APPEARANCE,
  LOCATION_STATUS_APPEARANCE,
  RESERVATION_STATUS_APPEARANCE,
  ROOM_STATUS_APPEARANCE,
  USER_STATUS_APPEARANCE,
} from './status/status-map'

/**
 * The documented text/background pairs used by components. Each one is checked by contrast.test.ts.
 * `minimum` is 4.5 for normal text and 3 for large text and UI boundaries (WCAG 1.4.3 / 1.4.11).
 */
export interface ContrastPair {
  description: string
  foreground: string
  background: string
  minimum: 4.5 | 3
}

const statusPairs: ContrastPair[] = [
  ...Object.values(ROOM_STATUS_APPEARANCE),
  ...Object.values(RESERVATION_STATUS_APPEARANCE),
  ...Object.values(USER_STATUS_APPEARANCE),
  ...Object.values(LOCATION_STATUS_APPEARANCE),
  ...Object.values(EMAIL_STATUS_APPEARANCE),
  ...Object.values(MAINTENANCE_STATUS_APPEARANCE),
  ...Object.values(HOTEL_STATUS_APPEARANCE),
].map(({ label, token }) => ({
  description: `Insignia «${label}»`,
  foreground: `${token}-fg`,
  background: `${token}-bg`,
  minimum: 4.5,
}))

export const CONTRAST_PAIRS: ContrastPair[] = [
  // Text on surfaces
  { description: 'Texto principal sobre tarjeta', foreground: '--text-primary', background: '--surface-card', minimum: 4.5 },
  { description: 'Texto principal sobre página', foreground: '--text-primary', background: '--surface-page', minimum: 4.5 },
  { description: 'Texto secundario sobre tarjeta', foreground: '--text-secondary', background: '--surface-card', minimum: 4.5 },
  { description: 'Texto secundario sobre página', foreground: '--text-secondary', background: '--surface-page', minimum: 4.5 },
  { description: 'Texto terciario sobre tarjeta', foreground: '--text-tertiary', background: '--surface-card', minimum: 4.5 },
  { description: 'Texto terciario sobre página', foreground: '--text-tertiary', background: '--surface-page', minimum: 4.5 },
  { description: 'Texto terciario sobre fondo hundido', foreground: '--text-tertiary', background: '--surface-sunken', minimum: 4.5 },
  { description: 'Texto sobre fila seleccionada', foreground: '--text-primary', background: '--surface-selected', minimum: 4.5 },
  { description: 'Texto secundario sobre fila seleccionada', foreground: '--text-secondary', background: '--surface-selected', minimum: 4.5 },
  { description: 'Enlace sobre tarjeta', foreground: '--text-link', background: '--surface-card', minimum: 4.5 },
  { description: 'Texto de error sobre tarjeta', foreground: '--text-danger', background: '--surface-card', minimum: 4.5 },
  { description: 'Texto de éxito sobre tarjeta', foreground: '--text-success', background: '--surface-card', minimum: 4.5 },
  // Buttons
  { description: 'Botón primario', foreground: '--action-primary-fg', background: '--action-primary-bg', minimum: 4.5 },
  { description: 'Botón primario (hover)', foreground: '--action-primary-fg', background: '--action-primary-bg-hover', minimum: 4.5 },
  { description: 'Botón primario (presionado)', foreground: '--action-primary-fg', background: '--action-primary-bg-active', minimum: 4.5 },
  { description: 'Botón secundario', foreground: '--action-secondary-fg', background: '--action-secondary-bg', minimum: 4.5 },
  { description: 'Botón secundario (hover)', foreground: '--action-secondary-fg', background: '--action-secondary-bg-hover', minimum: 4.5 },
  { description: 'Botón secundario (presionado)', foreground: '--action-secondary-fg', background: '--action-secondary-bg-active', minimum: 4.5 },
  { description: 'Botón de peligro', foreground: '--action-danger-fg', background: '--action-danger-bg', minimum: 4.5 },
  { description: 'Botón de peligro (hover)', foreground: '--action-danger-fg', background: '--action-danger-bg-hover', minimum: 4.5 },
  { description: 'Botón fantasma sobre tarjeta', foreground: '--action-ghost-fg', background: '--surface-card', minimum: 4.5 },
  { description: 'Botón fantasma sobre hover', foreground: '--action-ghost-fg', background: '--surface-hover', minimum: 4.5 },
  // Feedback (toasts)
  { description: 'Aviso de éxito', foreground: '--feedback-success-fg', background: '--feedback-success-bg', minimum: 4.5 },
  { description: 'Aviso de error', foreground: '--feedback-danger-fg', background: '--feedback-danger-bg', minimum: 4.5 },
  { description: 'Aviso informativo', foreground: '--feedback-info-fg', background: '--feedback-info-bg', minimum: 4.5 },
  { description: 'Aviso de advertencia', foreground: '--feedback-warning-fg', background: '--feedback-warning-bg', minimum: 4.5 },
  // UI boundaries and focus (>= 3)
  { description: 'Borde de campo sobre tarjeta', foreground: '--border-control', background: '--surface-card', minimum: 3 },
  { description: 'Anillo de foco sobre tarjeta', foreground: '--focus-ring-color', background: '--surface-card', minimum: 3 },
  { description: 'Anillo de foco sobre página', foreground: '--focus-ring-color', background: '--surface-page', minimum: 3 },
  { description: 'Anillo de foco sobre fondo hundido', foreground: '--focus-ring-color', background: '--surface-sunken', minimum: 3 },
  { description: 'Contador de notificaciones', foreground: '--color-white', background: '--color-danger-700', minimum: 4.5 },
  { description: 'Indicador de turno abierto', foreground: '--color-secondary-900', background: '--color-secondary-100', minimum: 4.5 },
  ...statusPairs,
]
