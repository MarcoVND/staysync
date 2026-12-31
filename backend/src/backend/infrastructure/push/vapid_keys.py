"""The VAPID key pair as the browsers and the settings write it: base64url without padding."""

import base64
from dataclasses import dataclass

from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from py_vapid import Vapid

PRIVATE_KEY_BYTES = 32


@dataclass(frozen=True, slots=True)
class VapidKeyPair:
    public_key: str
    private_key: str


def generate_vapid_keys() -> VapidKeyPair:
    vapid = Vapid()
    vapid.generate_keys()
    secret = vapid.private_key.private_numbers().private_value
    return VapidKeyPair(
        public_key=public_key_of(vapid),
        private_key=_encode(secret.to_bytes(PRIVATE_KEY_BYTES, "big")),
    )


def public_key_of(vapid: Vapid) -> str:
    return _encode(vapid.public_key.public_bytes(Encoding.X962, PublicFormat.UncompressedPoint))


def _encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")
