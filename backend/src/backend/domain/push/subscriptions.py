"""The Web Push subscription of a browser (RFC 8030, keys of RFC 8291)."""

import base64
import binascii
from dataclasses import dataclass
from urllib.parse import urlsplit

from backend.domain.errors import ConflictError, FieldValidationError

PUSH_SUBSCRIPTION_TAKEN = "push_subscription_taken"

MAX_ENDPOINT_LENGTH = 2048
P256DH_KEY_BYTES = 65  # an uncompressed P-256 point, which starts with 0x04
AUTH_KEY_BYTES = 16

# The API calls the endpoint the browser sends, so only the push services of the browsers are accepted:
# any other address would let a user make the server call whatever they want (SSRF). A subdomain is valid too.
PUSH_SERVICE_HOSTS = (
    "fcm.googleapis.com",  # Chrome, Edge on Android, Brave, Opera, Samsung Internet
    "jmt17.google.com",  # Chrome
    "push.services.mozilla.com",  # Firefox
    "push.apple.com",  # Safari
    "notify.windows.com",  # Edge on Windows
)

ENDPOINT_MESSAGE = "El servicio de notificaciones de este navegador no es compatible"
KEY_MESSAGE = "La llave de la suscripción no es válida"


@dataclass(frozen=True, slots=True)
class NewPushSubscription:
    user_id: int
    endpoint: str
    p256dh_key: str
    auth_key: str
    user_agent: str | None = None


@dataclass(frozen=True, slots=True)
class PushSubscription:
    """A device to send to."""

    id: int
    endpoint: str
    p256dh_key: str
    auth_key: str


def validate_push_subscription(subscription: NewPushSubscription) -> None:
    if not _is_push_service(subscription.endpoint):
        raise FieldValidationError("endpoint", ENDPOINT_MESSAGE)
    public_key = _decode(subscription.p256dh_key)
    if public_key is None or len(public_key) != P256DH_KEY_BYTES or public_key[0] != 0x04:
        raise FieldValidationError("keys.p256dh", KEY_MESSAGE)
    secret = _decode(subscription.auth_key)
    if secret is None or len(secret) != AUTH_KEY_BYTES:
        raise FieldValidationError("keys.auth", KEY_MESSAGE)


def push_subscription_taken() -> ConflictError:
    """The endpoint belongs to an account of another hotel, which this hotel cannot see nor replace."""
    return ConflictError(
        PUSH_SUBSCRIPTION_TAKEN,
        "Este dispositivo tiene las notificaciones activas con otra cuenta. Actívalas de nuevo.",
    )


def _is_push_service(endpoint: str) -> bool:
    if len(endpoint) > MAX_ENDPOINT_LENGTH or not endpoint.isascii() or not endpoint.isprintable():
        return False
    try:
        parts = urlsplit(endpoint)
        port = parts.port
    except ValueError:
        return False
    # `netloc` must be just the host: a user, a password or a backslash make parsers disagree on it.
    host = parts.hostname or ""
    if parts.scheme != "https" or parts.netloc.lower() not in {host, f"{host}:443"}:
        return False
    return port in {None, 443} and any(
        host == service or host.endswith(f".{service}") for service in PUSH_SERVICE_HOSTS
    )


def _decode(value: str) -> bytes | None:
    """Base64url with or without padding, as the browsers send it."""
    try:
        return base64.b64decode(
            value.rstrip("=") + "=" * (-len(value.rstrip("=")) % 4), altchars=b"-_", validate=True
        )
    except binascii.Error, ValueError:
        return None
