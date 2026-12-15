import type { UserStatus } from '../../shared/design-system'
import type { UserSummary } from './users-api'

/** A user who has not defined a password is «pendiente»; otherwise the active flag decides. */
export function statusOf(user: UserSummary): UserStatus {
  if (!user.is_active) return 'inactive'
  return user.pending_activation ? 'pending_activation' : 'active'
}
