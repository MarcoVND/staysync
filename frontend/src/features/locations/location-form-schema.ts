import { z } from 'zod'

const MAX_NAME_LENGTH = 80
const MAX_ADDRESS_LENGTH = 255

/** One schema for «Nueva locación» and «Editar locación»; the API repeats the same rules. */
export const locationFormSchema = z.object({
  name: z
    .string()
    .trim()
    .min(1, 'Escribe el nombre de la locación')
    .max(MAX_NAME_LENGTH, `El nombre no puede tener más de ${MAX_NAME_LENGTH} caracteres`),
  address: z
    .string()
    .trim()
    .min(1, 'Escribe la dirección de la locación')
    .max(MAX_ADDRESS_LENGTH, `La dirección no puede tener más de ${MAX_ADDRESS_LENGTH} caracteres`),
})

export type LocationFormValues = z.input<typeof locationFormSchema>

export const EMPTY_LOCATION_FORM_VALUES: LocationFormValues = { name: '', address: '' }

export function locationToFormValues(location: {
  name: string
  address: string
}): LocationFormValues {
  return { name: location.name, address: location.address }
}
