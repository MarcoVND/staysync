import secrets

from backend.domain.ports import TokenGenerator

TOKEN_BYTES = 32  # 256 bits of randomness


class SecretsTokenGenerator(TokenGenerator):
    def generate(self) -> str:
        return secrets.token_urlsafe(TOKEN_BYTES)
