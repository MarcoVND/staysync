"""Email queue and worker (TEC-08) against PostgreSQL with the real roles and row-level security."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from typer.testing import CliRunner

from backend.application.emails import EmailDispatcher, PlatformEmailService
from backend.cli.email_worker import app as email_worker_app
from backend.cli.send_test_email import app as send_test_email_app
from backend.domain.audit import AuditActor
from backend.domain.emails import NewEmail, PlatformEmailType, RetryPolicy
from backend.domain.enums import EmailType
from backend.domain.errors import (
    MissingTemplateVariablesError,
    PermanentEmailError,
    TransientEmailError,
)
from backend.infrastructure.database.audit import SqlAlchemyPlatformAuditLog
from backend.infrastructure.database.email_queue import (
    SqlAlchemyActiveHotelDirectory,
    SqlAlchemyEmailQueue,
)
from backend.infrastructure.database.email_scopes import SqlAlchemyHotelEmailScopeFactory
from backend.infrastructure.database.tenant_context import PostgresTenantContext
from backend.infrastructure.email.jinja_renderer import JinjaEmailRenderer
from tests.integration.conftest import TEST_HOTEL_SLUG
from tests.integration.tenancy import TwoHotels
from tests.unit.email_fakes import FakeEmailSender
from tests.unit.email_templates_data import SAMPLE_HOTEL_DATA, SAMPLE_PLATFORM_DATA
from tests.unit.fakes import FakeClock

runner = CliRunner()


@pytest.fixture
def worker_clock() -> FakeClock:
    """An hour ahead of the database clock: rows created by the test are already due."""
    return FakeClock(datetime.now(UTC) + timedelta(hours=1))


FROM_ADDRESS = "noreply@staysync.mx"
RESET_EMAIL = (EmailType.PASSWORD_RESET, SAMPLE_HOTEL_DATA[EmailType.PASSWORD_RESET])
CHANGED_EMAIL = (EmailType.PASSWORD_CHANGED, SAMPLE_HOTEL_DATA[EmailType.PASSWORD_CHANGED])


async def enqueue(
    app_session_factory, hotel_id: int, email_type_and_data=CHANGED_EMAIL, **extra
) -> int:
    email_type, data = email_type_and_data
    async with app_session_factory() as session, session.begin():
        await PostgresTenantContext(session).activate(hotel_id)
        return await SqlAlchemyEmailQueue(session).enqueue(
            NewEmail(email_type, "ana@example.com", data, **extra)
        )


async def email_rows(session_factory) -> list:
    async with session_factory() as session:
        return list(
            (
                await session.execute(text("SELECT * FROM email_notifications ORDER BY id"))
            ).mappings()
        )


def build_dispatcher(
    app_session_factory, sender, worker_clock, batch_size: int = 20
) -> EmailDispatcher:
    return EmailDispatcher(
        hotels=SqlAlchemyActiveHotelDirectory(app_session_factory),
        scopes=SqlAlchemyHotelEmailScopeFactory(app_session_factory),
        renderer=JinjaEmailRenderer(),
        sender=sender,
        clock=worker_clock,
        retry_policy=RetryPolicy(),
        from_address=FROM_ADDRESS,
        batch_size=batch_size,
    )


async def test_enqueue_inserts_a_queued_row_for_the_hotel_of_the_transaction(
    app_session_factory, session_factory, hotel_id: int
):
    email_id = await enqueue(app_session_factory, hotel_id)

    [row] = await email_rows(session_factory)
    assert row["id"] == email_id
    assert (row["hotel_id"], row["status"], row["attempt_count"]) == (hotel_id, "queued", 0)
    assert row["type"] == "password_changed"
    assert row["recipient_email"] == "ana@example.com"
    assert row["template_data"] == SAMPLE_HOTEL_DATA[EmailType.PASSWORD_CHANGED]
    assert row["next_attempt_at"] is None and row["sent_at"] is None


async def test_a_rolled_back_transaction_drops_the_email(
    app_session_factory, session_factory, hotel_id: int
):
    async with app_session_factory() as session:
        await session.begin()
        await PostgresTenantContext(session).activate(hotel_id)
        await SqlAlchemyEmailQueue(session).enqueue(
            NewEmail(*CHANGED_EMAIL[:1], "a@example.com", CHANGED_EMAIL[1])
        )
        await session.rollback()

    assert await email_rows(session_factory) == []


async def test_an_operation_that_fails_after_enqueueing_leaves_no_email(
    app_session_factory, session_factory, hotel_id: int
):
    with pytest.raises(RuntimeError):
        async with app_session_factory() as session, session.begin():
            await PostgresTenantContext(session).activate(hotel_id)
            await SqlAlchemyEmailQueue(session).enqueue(
                NewEmail(*CHANGED_EMAIL[:1], "a@example.com", CHANGED_EMAIL[1])
            )
            raise RuntimeError("the business operation failed")

    assert await email_rows(session_factory) == []


def test_an_email_missing_template_variables_cannot_even_be_built():
    with pytest.raises(MissingTemplateVariablesError):
        NewEmail(EmailType.ACCOUNT_SETUP, "ana@example.com", {"full_name": "Ana"})


async def test_the_worker_sends_the_due_email_and_stores_the_provider_id_and_time(
    app_session_factory, session_factory, hotel_id: int, worker_clock
):
    await enqueue(app_session_factory, hotel_id)
    sender = FakeEmailSender()

    summary = await build_dispatcher(app_session_factory, sender, worker_clock).run_once()

    assert summary.sent == 1
    [row] = await email_rows(session_factory)
    assert (row["status"], row["provider_message_id"], row["sent_at"]) == (
        "sent",
        "provider-1",
        worker_clock.now(),
    )
    assert row["error_message"] is None
    assert sender.sent[0].sender == "Hotel Test <noreply@staysync.mx>"
    assert "Hotel Test" in sender.sent[0].html
    # Sent emails are not sent again.
    await build_dispatcher(app_session_factory, sender, worker_clock).run_once()
    assert len(sender.sent) == 1


async def test_each_hotel_gets_its_own_name_and_only_its_own_emails(
    app_session_factory, session_factory, two_hotels: TwoHotels, worker_clock
):
    await enqueue(app_session_factory, two_hotels.a.hotel_id)
    await enqueue(app_session_factory, two_hotels.b.hotel_id)
    sender = FakeEmailSender()

    await build_dispatcher(app_session_factory, sender, worker_clock).run_once()

    assert sorted(message.sender.split(" <")[0] for message in sender.sent) == [
        two_hotels.a.name,
        two_hotels.b.name,
    ]
    assert {row["status"] for row in await email_rows(session_factory)} == {"sent"}


async def test_secret_links_are_removed_from_the_row_when_it_is_sent(
    app_session_factory, session_factory, hotel_id: int, worker_clock
):
    await enqueue(app_session_factory, hotel_id, RESET_EMAIL)
    [queued] = await email_rows(session_factory)
    assert "reset_link" in queued["template_data"]
    sender = FakeEmailSender()

    await build_dispatcher(app_session_factory, sender, worker_clock).run_once()

    [row] = await email_rows(session_factory)
    assert "SECRET-RESET" in sender.sent[0].html
    assert row["status"] == "sent"
    assert "reset_link" not in row["template_data"]
    assert "SECRET-RESET" not in str(row["template_data"])


async def test_failures_retry_with_growing_waits_then_fail_and_clean_the_secrets(
    app_session_factory, session_factory, hotel_id: int, worker_clock
):
    await enqueue(app_session_factory, hotel_id, RESET_EMAIL)
    sender = FakeEmailSender([TransientEmailError(f"timeout {n}") for n in range(1, 5)])
    dispatcher = build_dispatcher(app_session_factory, sender, worker_clock)

    expected_waits = [timedelta(minutes=1), timedelta(minutes=5), timedelta(minutes=25)]
    for attempts_used, wait in enumerate(expected_waits, start=1):
        started = worker_clock.now()
        await dispatcher.run_once()
        [row] = await email_rows(session_factory)
        assert (row["status"], row["attempt_count"]) == ("queued", attempts_used)
        assert row["next_attempt_at"] - started == wait
        assert row["error_message"] == f"timeout {attempts_used}"
        assert "reset_link" in row["template_data"]  # still needed for the next try
        await dispatcher.run_once()  # not due yet
        assert len(sender.sent) == attempts_used
        worker_clock.advance(wait)

    await dispatcher.run_once()

    [row] = await email_rows(session_factory)
    assert (row["status"], row["attempt_count"], row["error_message"]) == ("failed", 3, "timeout 4")
    assert row["sent_at"] is None and row["next_attempt_at"] is None
    assert "reset_link" not in row["template_data"]
    assert [message.idempotency_key for message in sender.sent] == [
        f"email-{hotel_id}-{row['id']}-{n}" for n in range(4)
    ]


async def test_a_permanent_error_fails_at_once(
    app_session_factory, session_factory, hotel_id: int, worker_clock
):
    await enqueue(app_session_factory, hotel_id)
    sender = FakeEmailSender([PermanentEmailError("Resend respondió 422 validation_error")])

    await build_dispatcher(app_session_factory, sender, worker_clock).run_once()

    [row] = await email_rows(session_factory)
    assert (row["status"], row["attempt_count"]) == ("failed", 0)
    assert row["error_message"] == "Resend respondió 422 validation_error"


async def test_scheduled_emails_wait_for_their_time(
    app_session_factory, session_factory, hotel_id: int, worker_clock
):
    await enqueue(
        app_session_factory, hotel_id, scheduled_for=worker_clock.now() + timedelta(days=1)
    )
    sender = FakeEmailSender()
    dispatcher = build_dispatcher(app_session_factory, sender, worker_clock)

    await dispatcher.run_once()
    assert sender.sent == []

    worker_clock.advance(timedelta(days=1))
    await dispatcher.run_once()
    assert len(sender.sent) == 1


async def test_hotels_that_are_not_active_are_skipped(
    app_session_factory, session_factory, hotel_id: int, worker_clock
):
    await enqueue(app_session_factory, hotel_id)
    async with session_factory() as session, session.begin():
        await session.execute(text("UPDATE hotels SET status = 'suspended'"))
    sender = FakeEmailSender()

    await build_dispatcher(app_session_factory, sender, worker_clock).run_once()

    assert sender.sent == []
    assert (await email_rows(session_factory))[0]["status"] == "queued"


async def test_a_batch_takes_the_oldest_emails_first_and_no_more_than_its_size(
    app_session_factory, session_factory, hotel_id: int, worker_clock
):
    for _ in range(5):
        await enqueue(app_session_factory, hotel_id)
    sender = FakeEmailSender()

    await build_dispatcher(app_session_factory, sender, worker_clock, batch_size=2).run_once()

    assert [row["status"] for row in await email_rows(session_factory)] == [
        "sent",
        "sent",
        "queued",
        "queued",
        "queued",
    ]


async def test_two_workers_never_claim_the_same_email(
    app_session_factory, hotel_id: int, worker_clock
):
    await enqueue(app_session_factory, hotel_id)
    await enqueue(app_session_factory, hotel_id)
    scopes = SqlAlchemyHotelEmailScopeFactory(app_session_factory)

    async with scopes.open(hotel_id) as first_worker:
        first_claim = await first_worker.outbox.claim_due(worker_clock.now(), 1)
        async with scopes.open(hotel_id) as second_worker:
            # The first email is locked by the first worker: the second one gets the next.
            second_claim = await asyncio.wait_for(
                second_worker.outbox.claim_due(worker_clock.now(), 5), 5
            )

    assert len(first_claim) == 1
    assert [email.id for email in second_claim] == [first_claim[0].id + 1]


async def test_a_worker_inside_a_hotel_cannot_claim_the_emails_of_another(
    app_session_factory, two_hotels: TwoHotels, worker_clock
):
    await enqueue(app_session_factory, two_hotels.b.hotel_id)

    async with SqlAlchemyHotelEmailScopeFactory(app_session_factory).open(
        two_hotels.a.hotel_id
    ) as scope:
        assert await scope.outbox.claim_due(worker_clock.now(), 10) == []


async def test_attempt_count_is_limited_to_three(
    session_factory, app_session_factory, hotel_id: int
):
    email_id = await enqueue(app_session_factory, hotel_id)

    async with session_factory() as session:
        with pytest.raises(IntegrityError, match="attempt_count_range"):
            await session.execute(
                text("UPDATE email_notifications SET attempt_count = 4 WHERE id = :id"),
                {"id": email_id},
            )


async def test_the_queue_has_its_partial_index(session_factory):
    async with session_factory() as session:
        definition = (
            await session.execute(
                text(
                    "SELECT indexdef FROM pg_indexes WHERE indexname = 'ix_email_notifications_due'"
                )
            )
        ).scalar_one()

    assert "COALESCE(next_attempt_at, scheduled_for, created_at)" in definition
    assert "WHERE (status = 'queued'" in definition


async def test_a_platform_email_is_sent_directly_and_recorded_in_the_platform_log(
    platform_engine, session_factory
):
    from sqlalchemy.ext.asyncio import async_sessionmaker

    platform_sessions = async_sessionmaker(platform_engine, expire_on_commit=False)
    data = SAMPLE_PLATFORM_DATA[PlatformEmailType.PLATFORM_ACCOUNT_SETUP]
    sender = FakeEmailSender()

    async with platform_sessions() as session, session.begin():
        service = PlatformEmailService(
            JinjaEmailRenderer(), sender, SqlAlchemyPlatformAuditLog(session), FROM_ADDRESS
        )
        await service.send(
            PlatformEmailType.PLATFORM_ACCOUNT_SETUP, "luis@staysync.mx", data, AuditActor.system()
        )

    async with session_factory() as session:
        rows = list((await session.execute(text("SELECT * FROM platform_audit_logs"))).mappings())
        queued = (
            await session.execute(text("SELECT count(*) FROM email_notifications"))
        ).scalar_one()
    [row] = rows
    assert row["action"] == "email_sent"
    assert row["new_values"] == {
        "recipient": "luis@staysync.mx",
        "type": "platform_account_setup",
        "provider_message_id": "provider-1",
    }
    assert "SECRET-PLATFORM" not in str(dict(row))
    assert sender.sent[0].sender == "StaySync <noreply@staysync.mx>"
    assert queued == 0  # direct: it never touches the queue


async def test_the_worker_command_makes_one_pass_with_the_console_sender(
    app_session_factory, session_factory, hotel_id: int, caplog
):
    await enqueue(app_session_factory, hotel_id)

    with caplog.at_level("INFO"):
        result = await asyncio.to_thread(runner.invoke, email_worker_app, ["--once"])

    assert result.exit_code == 0, result.output
    assert "Enviados: 1" in result.output
    [row] = await email_rows(session_factory)
    assert row["status"] == "sent"
    assert row["provider_message_id"].startswith("console-")


async def test_the_test_email_command_queues_an_email_for_the_hotel(session_factory, hotel_id: int):
    result = await asyncio.to_thread(
        runner.invoke,
        send_test_email_app,
        ["--hotel", TEST_HOTEL_SLUG, "--to", "prueba@example.com", "--yes"],
    )

    assert result.exit_code == 0, result.output
    [row] = await email_rows(session_factory)
    assert (row["hotel_id"], row["recipient_email"], row["status"]) == (
        hotel_id,
        "prueba@example.com",
        "queued",
    )


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        (["--hotel", TEST_HOTEL_SLUG, "--to", "prueba@example.com"], "--yes"),
        (["--hotel", "no-existe", "--to", "prueba@example.com", "--yes"], "No existe un hotel"),
        (["--hotel", TEST_HOTEL_SLUG, "--to", "no-es-correo", "--yes"], "no es válido"),
    ],
)
async def test_the_test_email_command_refuses_bad_input(
    session_factory, hotel_id, arguments, message
):
    result = await asyncio.to_thread(runner.invoke, send_test_email_app, arguments)

    assert result.exit_code == 1
    assert message in result.output
    assert await email_rows(session_factory) == []
