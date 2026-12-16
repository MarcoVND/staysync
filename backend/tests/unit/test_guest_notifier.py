"""HU-29: the emails to the guest are queued by `GuestNotifier`, with display-ready data."""

from dataclasses import replace
from datetime import date, datetime, time
from decimal import Decimal

import pytest

from backend.application.emails import GuestNotifier, ListReservationEmails
from backend.domain.emails import EmailLogEntry, NewEmail
from backend.domain.enums import EmailStatus, EmailType
from backend.domain.errors import ResourceNotFoundError
from backend.domain.policies import PolicyValues
from backend.domain.ports import EmailLogReader, EmailQueue
from tests.unit.guest_notifier_fakes import InMemoryReservationEmailContexts, sample_context
from tests.unit.policy_fakes import DEFAULT_POLICIES, InMemoryHotelPoliciesRepository


class RecordingQueue(EmailQueue):
    def __init__(self) -> None:
        self.emails: list[NewEmail] = []

    async def enqueue(self, email: NewEmail) -> int:
        self.emails.append(email)
        return len(self.emails)


class Setup:
    def __init__(self, policies: PolicyValues = DEFAULT_POLICIES) -> None:
        self.contexts = InMemoryReservationEmailContexts()
        self.queue = RecordingQueue()
        self.notifier = GuestNotifier(
            self.contexts, InMemoryHotelPoliciesRepository(policies), self.queue
        )


async def test_the_confirmation_carries_everything_the_guest_needs():
    setup = Setup()

    assert await setup.notifier.notify_confirmed(1)

    [email] = setup.queue.emails
    assert email.email_type is EmailType.RESERVATION_CONFIRMED
    assert email.recipient_email == "lucia@correo.mx"
    assert email.reservation_id == 1
    assert email.payment_id is None
    assert dict(email.template_data) == {
        "guest_name": "Lucía Pérez",
        "folio": "R-000001",
        "check_in_date": "10 de marzo de 2026",
        "check_out_date": "14 de marzo de 2026",
        "location_name": "Centro, Playa",
        "rooms": [
            {"label": "101 · Doble", "value": "10 de marzo de 2026 al 13 de marzo de 2026"},
            {"label": "Suite 2 · Suite", "value": "11 de marzo de 2026 al 14 de marzo de 2026"},
        ],
        "total": "$4,800.00",
        "amount_paid": "$2,400.00",
        "balance_due": "$2,400.00",
        "check_in_time": "15:00",
        "check_out_time": "12:00",
    }


async def test_the_schedules_are_the_ones_of_the_hotel_policies():
    policies = replace(DEFAULT_POLICIES, check_in_time=time(14, 30))
    setup = Setup(policies)

    await setup.notifier.notify_confirmed(1)

    assert setup.queue.emails[0].template_data["check_in_time"] == "14:30"


async def test_the_changed_email_adds_what_changed():
    setup = Setup()

    await setup.notifier.notify_changed(1, "Se agregó una habitación.")

    [email] = setup.queue.emails
    assert email.email_type is EmailType.RESERVATION_CHANGED
    assert email.template_data["change_summary"] == "Se agregó una habitación."
    assert email.reservation_id == 1


async def test_the_rescheduled_email_adds_the_previous_dates():
    setup = Setup()

    await setup.notifier.notify_rescheduled(1, date(2026, 2, 1), date(2026, 2, 3))

    [email] = setup.queue.emails
    assert email.email_type is EmailType.RESERVATION_RESCHEDULED
    assert email.template_data["previous_check_in_date"] == "1 de febrero de 2026"
    assert email.template_data["previous_check_out_date"] == "3 de febrero de 2026"


async def test_the_cancelled_email_is_queued_for_the_reservation():
    setup = Setup()

    assert await setup.notifier.notify_cancelled(1)

    assert [email.email_type for email in setup.queue.emails] == [EmailType.RESERVATION_CANCELLED]


@pytest.mark.parametrize("guest_email", [None, ""])
async def test_a_guest_without_email_gets_nothing(guest_email):
    setup = Setup()
    setup.contexts.context = sample_context(guest_email=guest_email)

    results = [
        await setup.notifier.notify_confirmed(1),
        await setup.notifier.notify_changed(1, "Cambio"),
        await setup.notifier.notify_rescheduled(1, date(2026, 2, 1), date(2026, 2, 3)),
        await setup.notifier.notify_cancelled(1),
    ]

    assert results == [False] * 4
    assert setup.queue.emails == []


async def test_an_unknown_reservation_is_not_found_and_queues_nothing():
    setup = Setup()
    setup.contexts.missing = True

    with pytest.raises(ResourceNotFoundError):
        await setup.notifier.notify_confirmed(99)

    assert setup.queue.emails == []


async def test_a_stay_without_balance_shows_zero():
    setup = Setup()
    setup.contexts.context = sample_context(balance_due=Decimal("0"), paid_total=Decimal("4800"))

    await setup.notifier.notify_confirmed(1)

    data = setup.queue.emails[0].template_data
    assert (data["amount_paid"], data["balance_due"]) == ("$4,800.00", "$0.00")


class InMemoryEmailLog(EmailLogReader):
    def __init__(self, entries: list[EmailLogEntry] | None) -> None:
        self.entries = entries

    async def list_by_reservation(self, reservation_id: int) -> list[EmailLogEntry] | None:
        return self.entries


async def test_the_email_log_lists_the_entries_or_says_not_found():
    entry = EmailLogEntry(
        1,
        EmailType.RESERVATION_CONFIRMED,
        "lucia@correo.mx",
        EmailStatus.QUEUED,
        created_at=datetime(2026, 1, 1),
        sent_at=None,
    )

    assert await ListReservationEmails(InMemoryEmailLog([entry])).execute(1) == [entry]
    with pytest.raises(ResourceNotFoundError):
        await ListReservationEmails(InMemoryEmailLog(None)).execute(1)
