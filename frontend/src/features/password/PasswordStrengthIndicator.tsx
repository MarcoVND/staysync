import { CircleCheck, Circle } from 'lucide-react'

import { classNames } from '../../shared/design-system'
import { MIN_PASSWORD_LENGTH, evaluatePassword } from './password-strength'
import styles from './PasswordStrengthIndicator.module.css'

const SEGMENTS = [1, 2, 3, 4]

/** Live length and strength of the password: a bar plus text, announced politely while typing. */
export function PasswordStrengthIndicator({ password }: { password: string }) {
  const strength = evaluatePassword(password)
  const Icon = strength.meetsMinimum ? CircleCheck : Circle

  return (
    <div className={styles.indicator} data-testid="password-strength">
      <div className={styles.bar} aria-hidden="true">
        {SEGMENTS.map((segment) => (
          <span
            key={segment}
            className={classNames(styles.segment, segment <= strength.filledSegments && styles.filled)}
          />
        ))}
      </div>
      <p className={styles.text} aria-live="polite">
        <Icon size={14} aria-hidden="true" />{' '}
        {strength.meetsMinimum ? (
          <>
            Longitud válida. Seguridad: <span className={styles.level}>{strength.label}</span>
          </>
        ) : (
          <>
            {password.length} de {MIN_PASSWORD_LENGTH} caracteres como mínimo.{' '}
            <span className={styles.level}>{strength.label}</span>
          </>
        )}
      </p>
    </div>
  )
}
