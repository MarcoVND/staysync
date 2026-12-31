from py_vapid import Vapid

from backend.domain.ports import PushSender
from backend.infrastructure.config import MissingSettingError, Settings
from backend.infrastructure.push.vapid_keys import public_key_of
from backend.infrastructure.push.web_push_sender import WebPushSender


def build_push_sender(settings: Settings) -> PushSender | None:
    """The real channel, or None without VAPID keys (development): then the pushes only go to the log."""
    keys = settings.vapid_settings
    if keys is None:
        return None
    try:
        vapid = Vapid.from_string(keys.private_key)
    except Exception:  # the library lets through whatever the parser raises
        # `from None`: the original error may carry part of the key.
        raise MissingSettingError("STAYSYNC_VAPID_PRIVATE_KEY no es una clave válida.") from None
    if public_key_of(vapid) != keys.public_key:
        raise MissingSettingError(
            "STAYSYNC_VAPID_PUBLIC_KEY no corresponde a STAYSYNC_VAPID_PRIVATE_KEY."
        )
    return WebPushSender(vapid, keys.subject)
