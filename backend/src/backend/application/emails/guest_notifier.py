from datetime import date
from typing import Any

from backend.application.shared.require_found import require_found
from backend.domain.emails import NewEmail, TemplateData, format_date, format_pesos
from backend.domain.enums import EmailType
from backend.domain.policies import PolicyValues
from backend.domain.ports import (
    EmailQueue,
    HotelPoliciesRepository,
    ReservationEmailContextReader,
)
from backend.domain.reservations import ReservationEmailContext


class GuestNotifier:
    """Queues the emails about a reservation to its guest (HU-29, RF-44, RF-46).

    Call it from the use case that changes the reservation, after the change is saved and in the
    same transaction: the email is queued with it, and if the transaction rolls back the email
    disappears. The message is built here, when it is queued, and kept as a snapshot in
    `email_notifications.template_data`: if the reservation changes later, the confirmation that was
    sent still says what was confirmed. The worker only adds the hotel name (header and sender).

    A guest without an email gets nothing: every method returns whether an email was queued.
    The hotel's check-in and check-out times are the policies at the moment of the notice.
    """

    def __init__(
        self,
        contexts: ReservationEmailContextReader,
        policies: HotelPoliciesRepository,
        email_queue: EmailQueue,
    ) -> None:
        self._contexts = contexts
        self._policies = policies
        self._email_queue = email_queue

    async def notify_confirmed(self, reservation_id: int) -> bool:
        return await self._notify(EmailType.RESERVATION_CONFIRMED, reservation_id)

    async def notify_changed(self, reservation_id: int, change_summary: str) -> bool:
        """`change_summary` is a short sentence in Spanish: what changed in the reservation."""
        return await self._notify(
            EmailType.RESERVATION_CHANGED, reservation_id, {"change_summary": change_summary}
        )

    async def notify_rescheduled(
        self, reservation_id: int, previous_check_in: date, previous_check_out: date
    ) -> bool:
        """The reservation already has its new dates; the previous ones are what it had before."""
        return await self._notify(
            EmailType.RESERVATION_RESCHEDULED,
            reservation_id,
            {
                "previous_check_in_date": format_date(previous_check_in),
                "previous_check_out_date": format_date(previous_check_out),
            },
        )

    async def notify_cancelled(self, reservation_id: int) -> bool:
        return await self._notify(EmailType.RESERVATION_CANCELLED, reservation_id)

    async def _notify(
        self,
        email_type: EmailType,
        reservation_id: int,
        extra_data: TemplateData | None = None,
    ) -> bool:
        context = require_found("reservation", await self._contexts.get(reservation_id))
        if not context.guest_email:
            return False
        policies = require_found("policies", await self._policies.get())
        await self._email_queue.enqueue(
            NewEmail(
                email_type=email_type,
                recipient_email=context.guest_email,
                template_data={
                    **_reservation_data(context, policies.values),
                    **(extra_data or {}),
                },
                reservation_id=reservation_id,
            )
        )
        return True


def _reservation_data(context: ReservationEmailContext, policies: PolicyValues) -> dict[str, Any]:
    """Display-ready values: dates without weekday, amounts in pesos, times as HH:MM of the hotel."""
    return {
        "guest_name": context.guest_name,
        "folio": context.folio,
        "check_in_date": format_date(context.check_in_date),
        "check_out_date": format_date(context.check_out_date),
        "location_name": ", ".join(context.location_names),
        "rooms": [
            {
                "label": f"{stay.room_code} · {stay.room_type_name}",
                "value": f"{format_date(stay.check_in_date)} al {format_date(stay.check_out_date)}",
            }
            for stay in context.stays
        ],
        "total": format_pesos(context.total),
        "amount_paid": format_pesos(context.paid_total),
        "balance_due": format_pesos(context.balance_due),
        "check_in_time": f"{policies.check_in_time:%H:%M}",
        "check_out_time": f"{policies.check_out_time:%H:%M}",
    }
