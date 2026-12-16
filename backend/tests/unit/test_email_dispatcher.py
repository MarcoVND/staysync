import asyncio
from datetime import UTC, datetime, timedelta

import pytest

from backend.application.emails import DispatchSummary, EmailDispatcher, EmailWorker
from backend.application.emails.dispatch_emails import MAX_ERROR_MESSAGE_LENGTH
from backend.domain.emails import RetryPolicy
from backend.domain.enums import EmailType
from backend.domain.errors import PermanentEmailError, TransientEmailError
from backend.infrastructure.email.jinja_renderer import JinjaEmailRenderer
from tests.unit.email_fakes import FakeEmailSender, InMemoryHotels
from tests.unit.email_templates_data import SAMPLE_HOTEL_DATA
from tests.unit.fakes import FakeClock

FROM_ADDRESS = "noreply@staysync.mx"


class Setup:
    def __init__(self, sender: FakeEmailSender | None = None) -> None:
        self.hotels = InMemoryHotels()
        self.sender = sender or FakeEmailSender()
        self.clock = FakeClock(datetime(2026, 12, 15, 10, 0, tzinfo=UTC))
        self.dispatcher = EmailDispatcher(
            hotels=self.hotels,
            scopes=self.hotels,
            renderer=JinjaEmailRenderer(),
            sender=self.sender,
            clock=self.clock,
            retry_policy=RetryPolicy(),
            from_address=FROM_ADDRESS,
            batch_size=10,
        )


async def test_a_due_email_is_sent_with_the_hotel_as_sender_and_recorded():
    setup = Setup()
    row = setup.hotels.add_hotel(1, "Hotel Real del Gorrión").add(10, 1)

    summary = await setup.dispatcher.run_once()

    assert summary == DispatchSummary(sent=1)
    assert (row.status, row.provider_message_id) == ("sent", "provider-1")
    assert row.sent_at == setup.clock.now()
    [message] = setup.sender.sent
    assert message.sender == "Hotel Real del Gorrión <noreply@staysync.mx>"
    assert message.recipient == "ana@example.com"
    assert "Hotel Real del Gorrión" in message.html
    assert message.idempotency_key == "email-1-10-0"


async def test_each_hotel_sends_with_its_own_name():
    setup = Setup()
    setup.hotels.add_hotel(1, "Hotel Uno").add(1, 1)
    setup.hotels.add_hotel(2, "Hotel Dos").add(1, 2)

    await setup.dispatcher.run_once()

    assert [message.sender.split(" <")[0] for message in setup.sender.sent] == [
        "Hotel Uno",
        "Hotel Dos",
    ]
    assert setup.hotels.opened == [1, 2]


async def test_secret_links_are_removed_once_the_email_is_sent():
    setup = Setup()
    data = SAMPLE_HOTEL_DATA[EmailType.PASSWORD_RESET]
    row = setup.hotels.add_hotel(1, "Hotel").add(1, 1, EmailType.PASSWORD_RESET, dict(data))

    await setup.dispatcher.run_once()

    assert "SECRET-RESET" in setup.sender.sent[0].html  # the message did carry the link
    assert row.status == "sent"
    assert "reset_link" not in row.template_data
    assert row.template_data["full_name"] == "Ana López"


async def test_a_transient_failure_retries_after_one_five_and_twenty_five_minutes_then_fails():
    errors = [TransientEmailError(f"fallo {n}") for n in range(1, 5)]
    setup = Setup(FakeEmailSender(list(errors)))
    row = setup.hotels.add_hotel(1, "Hotel").add(
        1, 1, EmailType.PASSWORD_RESET, dict(SAMPLE_HOTEL_DATA[EmailType.PASSWORD_RESET])
    )

    waits = []
    for expected_status in ("queued", "queued", "queued", "failed"):
        start = setup.clock.now()
        summary = await setup.dispatcher.run_once()
        assert row.status == expected_status
        if expected_status == "queued":
            assert summary == DispatchSummary(retried=1)
            waits.append(row.next_attempt_at - start)
            # Not due yet: a pass right now sends nothing.
            sent_before = len(setup.sender.sent)
            await setup.dispatcher.run_once()
            assert len(setup.sender.sent) == sent_before
            setup.clock.advance(waits[-1])

    assert waits == [timedelta(minutes=1), timedelta(minutes=5), timedelta(minutes=25)]
    assert row.error_message == "fallo 4"
    assert row.queued.attempt_count == 3
    assert "reset_link" not in row.template_data  # secrets leave the row when it fails for good
    assert len(setup.sender.sent) == 4
    assert [m.idempotency_key for m in setup.sender.sent] == [f"email-1-1-{n}" for n in range(4)]


async def test_a_retry_that_works_marks_the_email_sent():
    setup = Setup(FakeEmailSender([TransientEmailError("timeout")]))
    row = setup.hotels.add_hotel(1, "Hotel").add(1, 1)

    await setup.dispatcher.run_once()
    setup.clock.advance(timedelta(minutes=1))
    await setup.dispatcher.run_once()

    assert row.status == "sent"
    assert row.queued.attempt_count == 1


async def test_a_permanent_error_fails_immediately_without_retries():
    setup = Setup(FakeEmailSender([PermanentEmailError("Resend respondió 422")]))
    row = setup.hotels.add_hotel(1, "Hotel").add(1, 1)

    summary = await setup.dispatcher.run_once()

    assert summary == DispatchSummary(failed=1)
    assert (row.status, row.error_message, row.queued.attempt_count) == (
        "failed",
        "Resend respondió 422",
        0,
    )


async def test_an_email_that_cannot_be_rendered_fails_immediately():
    setup = Setup()
    row = setup.hotels.add_hotel(1, "Hotel").add(
        1, 1, EmailType.PASSWORD_RESET, {"full_name": "Ana"}
    )

    await setup.dispatcher.run_once()

    assert row.status == "failed"
    assert setup.sender.sent == []


async def test_an_unexpected_error_is_treated_as_transient_and_does_not_stop_the_batch():
    setup = Setup(FakeEmailSender([RuntimeError("boom")]))
    outbox = setup.hotels.add_hotel(1, "Hotel")
    first, second = outbox.add(1, 1), outbox.add(2, 1)

    await setup.dispatcher.run_once()

    assert (first.status, first.queued.attempt_count) == ("queued", 1)
    assert second.status == "sent"


async def test_long_error_messages_are_truncated():
    setup = Setup(FakeEmailSender([PermanentEmailError("x" * 5000)]))
    row = setup.hotels.add_hotel(1, "Hotel").add(1, 1)

    await setup.dispatcher.run_once()

    assert len(row.error_message) == MAX_ERROR_MESSAGE_LENGTH


async def test_one_hotel_failing_does_not_stop_the_others():
    setup = Setup()
    setup.hotels.add_hotel(1, "Hotel Uno").add(1, 1)
    healthy_row = setup.hotels.add_hotel(2, "Hotel Dos").add(1, 2)
    setup.hotels.broken_hotels.add(1)

    summary = await setup.dispatcher.run_once()

    assert summary == DispatchSummary(sent=1, hotels_with_errors=1)
    assert healthy_row.status == "sent"


async def test_the_batch_size_limits_the_emails_of_one_pass():
    setup = Setup()
    outbox = setup.hotels.add_hotel(1, "Hotel")
    for email_id in range(1, 16):
        outbox.add(email_id, 1)

    summary = await setup.dispatcher.run_once()

    assert summary.sent == 10


async def test_the_worker_runs_passes_until_it_is_told_to_stop():
    passes = []
    stop = asyncio.Event()

    async def run_once() -> DispatchSummary:
        passes.append(1)
        if len(passes) == 3:
            stop.set()
        return DispatchSummary()

    await asyncio.wait_for(EmailWorker(run_once, 0.01).run(stop), timeout=2)

    assert len(passes) == 3


async def test_the_worker_survives_a_failing_pass():
    calls = []
    stop = asyncio.Event()

    async def run_once() -> DispatchSummary:
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("database down")
        stop.set()
        return DispatchSummary()

    await asyncio.wait_for(EmailWorker(run_once, 0.01).run(stop), timeout=2)

    assert len(calls) == 2


async def test_the_worker_stops_immediately_when_signalled_during_the_wait():
    stop = asyncio.Event()

    async def run_once() -> DispatchSummary:
        stop.set()
        return DispatchSummary()

    await asyncio.wait_for(EmailWorker(run_once, 3600).run(stop), timeout=2)


GUEST_EMAIL_TYPES = [
    EmailType.RESERVATION_CONFIRMED,
    EmailType.RESERVATION_CHANGED,
    EmailType.RESERVATION_RESCHEDULED,
    EmailType.RESERVATION_CANCELLED,
    EmailType.PAYMENT_RECEIPT,
]


@pytest.mark.parametrize("email_type", GUEST_EMAIL_TYPES)
async def test_every_email_to_the_guest_shows_the_hotel_as_sender_and_in_the_header(email_type):
    setup = Setup()
    setup.hotels.add_hotel(1, "Hotel Real del Gorrión").add(
        10, 1, email_type, SAMPLE_HOTEL_DATA[email_type]
    )

    summary = await setup.dispatcher.run_once()

    assert summary == DispatchSummary(sent=1)
    [message] = setup.sender.sent
    assert message.sender == "Hotel Real del Gorrión <noreply@staysync.mx>"
    assert 'color:#ffffff;">Hotel Real del Gorrión</td>' in message.html
    assert message.text.startswith("Hotel Real del Gorrión\n")
