import { describe, expect, it } from 'vitest'

import { locationFormSchema, locationToFormValues } from './location-form-schema'

function messagesOf(values: { name: string; address: string }): Record<string, string[]> {
  const result = locationFormSchema.safeParse(values)
  if (result.success) return {}
  const messages: Record<string, string[]> = {}
  for (const issue of result.error.issues) {
    const field = String(issue.path[0])
    messages[field] = [...(messages[field] ?? []), issue.message]
  }
  return messages
}

describe('locationFormSchema', () => {
  it('accepts a name and an address and trims them', () => {
    const parsed = locationFormSchema.parse({ name: '  Torre Norte ', address: ' Av. Reforma 100 ' })

    expect(parsed).toEqual({ name: 'Torre Norte', address: 'Av. Reforma 100' })
  })

  it('requires the name and the address, with the messages of the API', () => {
    expect(messagesOf({ name: '   ', address: '' })).toEqual({
      name: ['Escribe el nombre de la locación'],
      address: ['Escribe la dirección de la locación'],
    })
  })

  it('limits the name to 80 characters and the address to 255', () => {
    expect(messagesOf({ name: 'x'.repeat(81), address: 'y'.repeat(256) })).toEqual({
      name: ['El nombre no puede tener más de 80 caracteres'],
      address: ['La dirección no puede tener más de 255 caracteres'],
    })
    expect(messagesOf({ name: 'x'.repeat(80), address: 'y'.repeat(255) })).toEqual({})
  })

  it('turns a saved location into the values of the form', () => {
    expect(locationToFormValues({ name: 'Centro', address: 'Calle 1' })).toEqual({
      name: 'Centro',
      address: 'Calle 1',
    })
  })
})
