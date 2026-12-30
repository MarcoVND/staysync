from collections.abc import Sequence

from cryptography.fernet import Fernet, MultiFernet

from backend.domain.ports import SecretCipher


class FernetSecretCipher(SecretCipher):
    """Authenticated encryption. The first key encrypts; all of them decrypt (key rotation)."""

    def __init__(self, keys: Sequence[str]) -> None:
        self._fernet = MultiFernet([Fernet(key) for key in keys])

    def encrypt(self, plain_text: str) -> str:
        return self._fernet.encrypt(plain_text.encode()).decode()

    def decrypt(self, cipher_text: str) -> str:
        return self._fernet.decrypt(cipher_text).decode()
