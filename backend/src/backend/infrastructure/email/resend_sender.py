import logging

import httpx

from backend.domain.emails import OutgoingEmail
from backend.domain.errors import PermanentEmailError, TransientEmailError
from backend.domain.ports import EmailSender

RESEND_EMAILS_URL = "https://api.resend.com/emails"
REQUEST_TIMEOUT_SECONDS = 10.0
CONCURRENT_IDEMPOTENT_REQUESTS = "concurrent_idempotent_requests"
# 4xx statuses that are worth retrying: timeout and rate limit (409 only when it says "concurrent"),
# plus 401/403, which mean StaySync's configuration is wrong (bad or revoked key, unverified domain),
# not the email: retrying gives the team time to fix it instead of losing every email meanwhile.
RETRYABLE_CLIENT_STATUSES = frozenset({401, 403, 408, 429})

logger = logging.getLogger(__name__)


class ResendEmailSender(EmailSender):
    """Sends through the Resend REST API (`POST /emails`).

    Network failures, timeouts, 429, 5xx and configuration errors (401/403) are transient. Any other
    4xx (invalid parameters, same idempotency key with another body) is permanent: repeating the
    request cannot help.
    """

    def __init__(
        self,
        api_key: str,
        client: httpx.AsyncClient | None = None,
        timeout_seconds: float = REQUEST_TIMEOUT_SECONDS,
        url: str = RESEND_EMAILS_URL,
    ) -> None:
        self._api_key = api_key
        self._client = client or httpx.AsyncClient()
        self._timeout = httpx.Timeout(timeout_seconds)
        self._url = url

    async def send(self, email: OutgoingEmail) -> str:
        try:
            response = await self._client.post(
                self._url,
                json={
                    "from": email.sender,
                    "to": [email.recipient],
                    "subject": email.subject,
                    "html": email.html,
                    "text": email.text,
                },
                headers={
                    "Authorization": f"Bearer {self._api_key}",
                    "Idempotency-Key": email.idempotency_key,
                },
                timeout=self._timeout,
            )
        except httpx.HTTPError as error:
            raise TransientEmailError(
                f"No se pudo conectar con Resend: {type(error).__name__}"
            ) from error
        if response.is_success:
            return self._message_id(response)
        raise self._error_for(response)

    @staticmethod
    def _message_id(response: httpx.Response) -> str:
        try:
            return str(response.json()["id"])
        except (ValueError, KeyError, TypeError) as error:
            raise TransientEmailError("Resend respondió sin el id del mensaje.") from error

    @staticmethod
    def _error_for(response: httpx.Response) -> Exception:
        try:
            body = response.json()
            error_name = str(body.get("name", ""))
            detail = str(body.get("message", ""))
        except ValueError, AttributeError:
            error_name, detail = "", response.text[:200]
        description = f"Resend respondió {response.status_code} {error_name}: {detail}".strip()
        retryable = (
            response.status_code >= 500
            or response.status_code in RETRYABLE_CLIENT_STATUSES
            or error_name == CONCURRENT_IDEMPOTENT_REQUESTS
        )
        return TransientEmailError(description) if retryable else PermanentEmailError(description)
