import logging
from uuid import uuid4

from backend.domain.emails import OutgoingEmail
from backend.domain.ports import EmailSender

logger = logging.getLogger(__name__)


class ConsoleEmailSender(EmailSender):
    """Development sender: writes the message to the log and returns a fake id. Nothing leaves the machine."""

    async def send(self, email: OutgoingEmail) -> str:
        logger.info(
            "Correo (modo desarrollo, no se envió)\nDe: %s\nPara: %s\nAsunto: %s\n\n%s",
            email.sender,
            email.recipient,
            email.subject,
            email.text,
        )
        return f"console-{uuid4()}"
