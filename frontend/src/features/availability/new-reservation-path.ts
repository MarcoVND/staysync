/**
 * Where «Crear reservación» takes the receptionist (the wizard is HU-13): the stay and the rooms
 * ride in the query string, so the wizard opens with them already chosen.
 */
export function newReservationPath(selection: {
  checkIn: string
  checkOut: string
  roomIds: readonly number[]
  guests: number
}): string {
  const params = new URLSearchParams({
    llegada: selection.checkIn,
    salida: selection.checkOut,
    habitaciones: selection.roomIds.join(','),
    personas: String(selection.guests),
  })
  return `/reservaciones/nueva?${params.toString()}`
}

export function reservationPath(reservationId: number): string {
  return `/reservaciones/${reservationId}`
}

/** Where «Registrar anticipo ahora» goes: the reservation, asking to register the deposit (HU-21). */
export function registerDepositPath(reservationId: number): string {
  return `${reservationPath(reservationId)}?registrar-anticipo=1`
}
