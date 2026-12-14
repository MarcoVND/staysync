from fastapi_users.password import PasswordHelper

from backend.domain.ports import PasswordHasher


class PwdlibPasswordHasher(PasswordHasher):
    """Argon2 for new hashes; also verifies legacy bcrypt hashes (via FastAPI Users' PasswordHelper)."""

    def __init__(self) -> None:
        self._helper = PasswordHelper()

    def hash(self, password: str) -> str:
        return self._helper.hash(password)

    def verify(self, password: str, password_hash: str) -> bool:
        verified, _updated_hash = self._helper.verify_and_update(password, password_hash)
        return verified
