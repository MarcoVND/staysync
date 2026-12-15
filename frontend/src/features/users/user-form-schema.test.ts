import { describe, expect, it } from 'vitest'

import { userFormSchema, userToFormValues } from './user-form-schema'

const VALID = {
  full_name: 'Luis Pérez',
  email: 'luis@hotel.mx',
  role: 'receptionist',
  location_id: '',
}

function messagesOf(values: object): Record<string, string> {
  const result = userFormSchema.safeParse({ ...VALID, ...values })
  if (result.success) return {}
  return Object.fromEntries(
    result.error.issues.map((issue) => [String(issue.path[0]), issue.message]),
  )
}

describe('userFormSchema', () => {
  it('accepts a receptionist without location and trims the text', () => {
    const result = userFormSchema.parse({
      ...VALID,
      full_name: '  Luis Pérez ',
      email: ' luis@hotel.mx ',
    })

    expect(result.full_name).toBe('Luis Pérez')
    expect(result.email).toBe('luis@hotel.mx')
  })

  it('requires name, email and role', () => {
    expect(messagesOf({ full_name: '  ', email: '', role: '' })).toEqual({
      full_name: 'Escribe el nombre del usuario',
      email: 'Escribe el correo electrónico',
      role: 'Selecciona un rol',
    })
  })

  it('rejects an invalid email and a role that does not exist', () => {
    expect(messagesOf({ email: 'sin-arroba', role: 'dueño' })).toEqual({
      email: 'Escribe un correo válido, por ejemplo nombre@hotel.mx',
      role: 'Selecciona un rol',
    })
  })

  it('requires the location only for housekeeping', () => {
    expect(messagesOf({ role: 'housekeeping' })).toEqual({
      location_id: 'Selecciona la locación del personal de limpieza',
    })
    expect(messagesOf({ role: 'housekeeping', location_id: '7' })).toEqual({})
    expect(messagesOf({ role: 'manager' })).toEqual({})
  })
})

describe('userToFormValues', () => {
  it('fills the form with the saved values; selects hold text', () => {
    expect(
      userToFormValues({
        full_name: 'Rosa',
        email: 'rosa@hotel.mx',
        role: 'housekeeping',
        location: { id: 7 },
      }),
    ).toEqual({
      full_name: 'Rosa',
      email: 'rosa@hotel.mx',
      role: 'housekeeping',
      location_id: '7',
    })
  })

  it('leaves the location empty for roles that have none', () => {
    const values = userToFormValues({
      full_name: 'Bea',
      email: 'bea@hotel.mx',
      role: 'receptionist',
      location: null,
    })

    expect(values.location_id).toBe('')
    expect(userFormSchema.safeParse(values).success).toBe(true)
  })
})
