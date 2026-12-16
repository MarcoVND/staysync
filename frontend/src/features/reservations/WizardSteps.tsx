import { Check } from 'lucide-react'

import styles from './NewReservationPage.module.css'

const WIZARD_STEPS = ['Habitaciones y fechas', 'Huésped', 'Resumen'] as const

export interface WizardStepsProps {
  /** 1-based current step. */
  current: number
}

/** The three steps of the wizard. The current one is announced with `aria-current`, not just colored. */
export function WizardSteps({ current }: WizardStepsProps) {
  return (
    <ol className={styles.steps} aria-label="Pasos de la reservación">
      {WIZARD_STEPS.map((label, index) => {
        const number = index + 1
        const state = number < current ? 'done' : number === current ? 'current' : 'todo'
        return (
          <li
            key={label}
            className={styles.step}
            data-state={state}
            aria-current={state === 'current' ? 'step' : undefined}
          >
            <span className={styles.stepNumber} aria-hidden="true">
              {state === 'done' ? <Check size={14} /> : number}
            </span>
            <span>
              <span className={styles.stepCount}>{`Paso ${String(number)} de ${String(WIZARD_STEPS.length)}`}</span>
              {label}
            </span>
          </li>
        )
      })}
    </ol>
  )
}
