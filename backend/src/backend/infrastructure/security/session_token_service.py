import hashlib
import secrets

from backend.domain.ports import SessionTokenService


class Sha256SessionTokenService(SessionTokenService):
    """Opaque 256-bit tokens; only their SHA-256 digest is ever stored."""

    def generate(self) -> str:
        return secrets.token_urlsafe(32)

    def hash(self, token: str) -> str:
        return hashlib.sha256(token.encode()).hexdigest()
