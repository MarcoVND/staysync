/** What the edit screen leaves in the navigation state so the detail screen says the change was saved (HU-15). */
export interface ReservationModifiedState {
  reservationModified: { guestNotified: boolean }
}

/** The same for the rescheduling screen (HU-17). */
export interface ReservationRescheduledState {
  reservationRescheduled: { guestNotified: boolean }
}
