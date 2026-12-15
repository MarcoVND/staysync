import pytest

from backend.application.emails import PlatformEmailService
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.emails import PlatformEmailType
from backend.domain.errors import (
    InvalidEmailRecipientError,
    MissingTemplateVariablesError,
    PermanentEmailError,
)
from backend.domain.ports import PlatformAuditLog
from backend.infrastructure.email.console_sender import ConsoleEmailSender
from backend.infrastructure.email.jinja_renderer import JinjaEmailRenderer
from tests.unit.email_fakes import FakeEmailSender
from tests.unit.email_templates_data import SAMPLE_PLATFORM_DATA


class RecordingPlatformLog(PlatformAuditLog):
    def __init__(self) -> None:
        self.entries: list[AuditEntry] = []

    async def record(self, entry: AuditEntry, hotel_id: int | None = None) -> None:
        self.entries.append(entry)


def build(sender=None):
    sender = sender or FakeEmailSender()
    log = RecordingPlatformLog()
    return (
        PlatformEmailService(JinjaEmailRenderer(), sender, log, "noreply@staysync.mx"),
        sender,
        log,
    )


DATA = SAMPLE_PLATFORM_DATA[PlatformEmailType.PLATFORM_ACCOUNT_SETUP]


async def test_it_sends_directly_in_the_name_of_staysync_and_records_it():
    service, sender, log = build()

    provider_id = await service.send(
        PlatformEmailType.PLATFORM_ACCOUNT_SETUP,
        "luis@staysync.mx",
        DATA,
        actor=AuditActor.platform_member(5),
        ip_address="203.0.113.7",
    )

    assert provider_id == "provider-1"
    [message] = sender.sent
    assert message.sender == "StaySync <noreply@staysync.mx>"
    assert message.recipient == "luis@staysync.mx"
    assert "SECRET-PLATFORM" in message.html  # the recipient does get the link
    [entry] = log.entries
    assert entry.action == "email_sent"
    assert entry.actor.platform_user_id == 5
    assert entry.new_values == {
        "recipient": "luis@staysync.mx",
        "type": "platform_account_setup",
        "provider_message_id": "provider-1",
    }
    assert entry.ip_address == "203.0.113.7"


async def test_the_log_never_holds_the_secret_link():
    service, _, log = build()

    await service.send(PlatformEmailType.PLATFORM_ACCOUNT_SETUP, "luis@staysync.mx", DATA)

    assert "SECRET-PLATFORM" not in repr(log.entries)
    assert log.entries[0].actor.is_system


async def test_a_refused_message_is_not_recorded_as_sent():
    service, _, log = build(FakeEmailSender([PermanentEmailError("rechazado")]))

    with pytest.raises(PermanentEmailError):
        await service.send(PlatformEmailType.PLATFORM_ACCOUNT_SETUP, "luis@staysync.mx", DATA)

    assert log.entries == []


async def test_invalid_input_is_rejected_before_anything_is_sent():
    service, sender, log = build()

    with pytest.raises(MissingTemplateVariablesError):
        await service.send(
            PlatformEmailType.PLATFORM_ACCOUNT_SETUP, "luis@staysync.mx", {"full_name": "Luis"}
        )
    with pytest.raises(InvalidEmailRecipientError):
        await service.send(PlatformEmailType.PLATFORM_ACCOUNT_SETUP, "no-es-correo", DATA)

    assert sender.sent == [] and log.entries == []


async def test_the_console_sender_returns_a_fake_id_and_logs_the_message(caplog):
    service, _, _ = build(ConsoleEmailSender())

    with caplog.at_level("INFO"):
        provider_id = await service.send(
            PlatformEmailType.PLATFORM_ACCOUNT_SETUP, "luis@staysync.mx", DATA
        )

    assert provider_id.startswith("console-")
    assert "luis@staysync.mx" in caplog.text
    assert "Activa tu cuenta del panel de StaySync" in caplog.text
