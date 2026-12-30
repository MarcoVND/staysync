import { z } from 'zod'

export const CODE_LENGTH = 6

/** Digits only, so a code pasted as «123 456» or with a line break fits. */
export function normalizeCode(value: string): string {
  return value.replace(/\D/g, '').slice(0, CODE_LENGTH)
}

export const codeRule = z.string().regex(/^\d{6}$/, 'Escribe los 6 dígitos del código')
export const codeSchema = z.object({ code: codeRule })
