from uuid import uuid4

from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.emails import (
    PLATFORM_EMAIL_TEMPLATES,
    OutgoingEmail,
    PlatformEmailType,
    TemplateData,
    format_sender,
    validate_recipient,
)
from backend.domain.ports import EmailRenderer, EmailSender, PlatformAuditLog

PLATFORM_BRAND_NAME = "StaySync"
EMAIL_ENTITY_TYPE = "email"
EMAIL_SENT_ACTION = "email_sent"


class PlatformEmailService:
    """Sends an email of the StaySync team right away (no queue) and records it in the platform log.

    The log keeps the recipient, the type and the provider id; never the template data, which holds
    the secret links. If the provider refuses the message the error reaches the caller and nothing
    is recorded.
    """

    def __init__(
        self,
        renderer: EmailRenderer,
        sender: EmailSender,
        audit_log: PlatformAuditLog,
        from_address: str,
    ) -> None:
        self._renderer = renderer
        self._sender = sender
        self._audit_log = audit_log
        self._from_address = from_address

    async def send(
        self,
        email_type: PlatformEmailType,
        recipient_email: str,
        template_data: TemplateData,
        actor: AuditActor | None = None,
        ip_address: str | None = None,
    ) -> str:
        """Returns the provider message id."""
        validate_recipient(recipient_email)
        template = PLATFORM_EMAIL_TEMPLATES[email_type]
        template.validate(template_data)
        rendered = self._renderer.render(template, PLATFORM_BRAND_NAME, template_data)
        provider_message_id = await self._sender.send(
            OutgoingEmail(
                sender=format_sender(PLATFORM_BRAND_NAME, self._from_address),
                recipient=recipient_email,
                subject=rendered.subject,
                html=rendered.html,
                text=rendered.text,
                idempotency_key=f"platform-email-{uuid4()}",
            )
        )
        await self._audit_log.record(
            AuditEntry.of_change(
                actor=actor or AuditActor.system(),
                action=EMAIL_SENT_ACTION,
                entity_type=EMAIL_ENTITY_TYPE,
                entity_id=None,
                new_values={
                    "recipient": recipient_email,
                    "type": email_type,
                    "provider_message_id": provider_message_id,
                },
                ip_address=ip_address,
            )
        )
        return provider_message_id
