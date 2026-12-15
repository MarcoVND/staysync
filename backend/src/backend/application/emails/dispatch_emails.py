import logging
from dataclasses import dataclass

from backend.domain.emails import OutgoingEmail, QueuedEmail, RetryPolicy, format_sender
from backend.domain.errors import EmailRenderError, PermanentEmailError, TransientEmailError
from backend.domain.hotels import HotelProfile
from backend.domain.ports import (
    ActiveHotelDirectory,
    Clock,
    EmailRenderer,
    EmailSender,
    HotelEmailScope,
    HotelEmailScopeFactory,
)

logger = logging.getLogger(__name__)

MAX_ERROR_MESSAGE_LENGTH = 500


@dataclass(frozen=True, slots=True)
class DispatchSummary:
    sent: int = 0
    retried: int = 0
    failed: int = 0
    hotels_with_errors: int = 0

    def __add__(self, other: DispatchSummary) -> DispatchSummary:
        return DispatchSummary(
            self.sent + other.sent,
            self.retried + other.retried,
            self.failed + other.failed,
            self.hotels_with_errors + other.hotels_with_errors,
        )


class EmailDispatcher:
    """One pass over the queues: for each active hotel, send the emails that are due.

    Each hotel runs in its own transaction with its own tenant context, and the due emails are
    claimed with `FOR UPDATE SKIP LOCKED`, so two workers never send the same email. The row lock
    lasts until the transaction commits; if the process dies after the provider accepted a message
    but before the commit, the next worker repeats the request with the same idempotency key and the
    provider does not send it twice.
    """

    def __init__(
        self,
        hotels: ActiveHotelDirectory,
        scopes: HotelEmailScopeFactory,
        renderer: EmailRenderer,
        sender: EmailSender,
        clock: Clock,
        retry_policy: RetryPolicy,
        from_address: str,
        batch_size: int,
    ) -> None:
        self._hotels = hotels
        self._scopes = scopes
        self._renderer = renderer
        self._sender = sender
        self._clock = clock
        self._retry_policy = retry_policy
        self._from_address = from_address
        self._batch_size = batch_size

    async def run_once(self) -> DispatchSummary:
        summary = DispatchSummary()
        for hotel in await self._hotels.list_active():
            try:
                summary += await self._dispatch_hotel(hotel.id)
            except Exception:
                # One hotel's failure never stops the others.
                logger.exception("Email dispatch failed for hotel %s", hotel.id)
                summary += DispatchSummary(hotels_with_errors=1)
        return summary

    async def _dispatch_hotel(self, hotel_id: int) -> DispatchSummary:
        async with self._scopes.open(hotel_id) as scope:
            profile = await scope.hotels.get_current()
            if profile is None:
                return DispatchSummary()
            summary = DispatchSummary()
            for email in await scope.outbox.claim_due(self._clock.now(), self._batch_size):
                summary += await self._deliver(scope, profile, email)
            return summary

    async def _deliver(
        self, scope: HotelEmailScope, profile: HotelProfile, email: QueuedEmail
    ) -> DispatchSummary:
        try:
            rendered = self._renderer.render(email.template, profile.name, email.template_data)
            provider_message_id = await self._sender.send(
                OutgoingEmail(
                    sender=format_sender(profile.name, self._from_address),
                    recipient=email.recipient_email,
                    subject=rendered.subject,
                    html=rendered.html,
                    text=rendered.text,
                    idempotency_key=email.idempotency_key,
                )
            )
        except (PermanentEmailError, EmailRenderError) as error:
            return await self._fail(scope, email, str(error))
        except TransientEmailError as error:
            return await self._retry_or_fail(scope, email, str(error))
        except Exception as error:
            logger.exception("Unexpected error sending email %s of hotel %s", email.id, profile.id)
            return await self._retry_or_fail(scope, email, f"Error inesperado: {error!r}")
        await scope.outbox.record_sent(email, provider_message_id, self._clock.now())
        return DispatchSummary(sent=1)

    async def _retry_or_fail(
        self, scope: HotelEmailScope, email: QueuedEmail, error_message: str
    ) -> DispatchSummary:
        if not self._retry_policy.can_retry(email.attempt_count):
            return await self._fail(scope, email, error_message)
        delay = self._retry_policy.delay_before_retry(email.attempt_count + 1)
        await scope.outbox.record_retry(email, _truncate(error_message), self._clock.now() + delay)
        return DispatchSummary(retried=1)

    async def _fail(
        self, scope: HotelEmailScope, email: QueuedEmail, error_message: str
    ) -> DispatchSummary:
        await scope.outbox.record_failed(email, _truncate(error_message))
        return DispatchSummary(failed=1)


def _truncate(message: str) -> str:
    return message[:MAX_ERROR_MESSAGE_LENGTH]
