/** What the edit screen leaves in the navigation state so the detail screen says the change was saved (HU-15). */
export interface ReservationModifiedState {
  reservationModified: { guestNotified: boolean }
}

/** The same for the rescheduling screen (HU-17). */
export interface ReservationRescheduledState {
  reservationRescheduled: { guestNotified: boolean }
}

/** The same for the check-in screen (HU-18). `additionalCharge` is the extra person charge added, a decimal string. */
export interface ReservationCheckedInState {
  reservationCheckedIn: { additionalCharge: string }
}

/** The same for the check-out screen (HU-20). */
export interface ReservationCheckedOutState {
  reservationCheckedOut: { roomCount: number }
}
