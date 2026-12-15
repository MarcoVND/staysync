import hashlib

from backend.domain.ports import TokenHasher


class Sha256TokenHasher(TokenHasher):
    """Only the SHA-256 digest of a token is ever stored."""

    def hash(self, token: str) -> str:
        return hashlib.sha256(token.encode()).hexdigest()
