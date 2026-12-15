import { hotelClient } from '../../shared/auth'

/** `POST /api/auth/password/change`: 204; the sessions other than this one are closed. */
export function changePassword(currentPassword: string, newPassword: string): Promise<undefined> {
  return hotelClient.request<undefined>('/auth/password/change', {
    method: 'POST',
    body: { current_password: currentPassword, new_password: newPassword },
  })
}
