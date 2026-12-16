from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.application.emails import EmailDispatcher
from backend.domain.ports import EmailSender
from backend.infrastructure.clock import SystemClock
from backend.infrastructure.config import Settings
from backend.infrastructure.database.email_queue import SqlAlchemyActiveHotelDirectory
from backend.infrastructure.database.email_scopes import SqlAlchemyHotelEmailScopeFactory
from backend.infrastructure.email.console_sender import ConsoleEmailSender
from backend.infrastructure.email.jinja_renderer import JinjaEmailRenderer
from backend.infrastructure.email.resend_sender import ResendEmailSender


def build_email_sender(settings: Settings) -> EmailSender:
    """Resend when `STAYSYNC_RESEND_API_KEY` is set; otherwise the console sender (development)."""
    api_key = settings.resend_api_key_value
    if api_key is None:
        return ConsoleEmailSender()
    return ResendEmailSender(api_key, timeout_seconds=settings.email_request_timeout_seconds)


def build_email_dispatcher(
    settings: Settings, session_factory: async_sessionmaker[AsyncSession]
) -> EmailDispatcher:
    return EmailDispatcher(
        hotels=SqlAlchemyActiveHotelDirectory(session_factory),
        scopes=SqlAlchemyHotelEmailScopeFactory(session_factory),
        renderer=JinjaEmailRenderer(),
        sender=build_email_sender(settings),
        clock=SystemClock(),
        retry_policy=settings.email_retry_policy,
        from_address=settings.require_email_from(),
        batch_size=settings.email_worker_batch_size,
    )
