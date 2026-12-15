from backend.domain.errors import EmailAlreadyRegisteredError, WeakPasswordError
from backend.domain.ports import PasswordHasher, UserRepository
from backend.domain.users import NewUser, User, UserRole, normalize_email

MIN_PASSWORD_LENGTH = 10


class CreateInitialManager:
    def __init__(self, users: UserRepository, password_hasher: PasswordHasher) -> None:
        self._users = users
        self._password_hasher = password_hasher

    async def execute(self, full_name: str, email: str, password: str) -> User:
        if len(password) < MIN_PASSWORD_LENGTH:
            raise WeakPasswordError

        normalized_email = normalize_email(email)
        if await self._users.get_by_email(normalized_email) is not None:
            raise EmailAlreadyRegisteredError

        return await self._users.add(
            NewUser(
                full_name=full_name.strip(),
                email=normalized_email,
                password_hash=self._password_hasher.hash(password),
                role=UserRole.MANAGER,
            )
        )
