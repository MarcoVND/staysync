from datetime import timedelta

from backend.application.auth.dto import LoginCommand, LoginResult
from backend.application.auth.get_current_user import GetCurrentUser
from backend.domain.errors import InvalidCredentialsError
from backend.domain.ports import (
    Clock,
    PasswordHasher,
    SessionTokenService,
    TenantContext,
    UserRepository,
    UserSessionRepository,
)
from backend.domain.sessions import NewUserSession
from backend.domain.users import normalize_email


class LoginUser:
    def __init__(
        self,
        users: UserRepository,
        sessions: UserSessionRepository,
        tenant_context: TenantContext,
        password_hasher: PasswordHasher,
        token_service: SessionTokenService,
        clock: Clock,
        session_max_lifetime: timedelta,
        dummy_password_hash: str,
    ) -> None:
        self._users = users
        self._sessions = sessions
        self._tenant_context = tenant_context
        self._password_hasher = password_hasher
        self._token_service = token_service
        self._clock = clock
        self._session_max_lifetime = session_max_lifetime
        # Verified when the email is unknown so the response time does not reveal it.
        self._dummy_password_hash = dummy_password_hash

    async def execute(self, command: LoginCommand) -> LoginResult:
        normalized_email = normalize_email(command.email)
        # The hotel of the user is unknown before logging in: find it, then scope the transaction to it.
        hotel_id = await self._users.find_hotel_id_by_email(normalized_email)
        user = None
        if hotel_id is not None:
            await self._tenant_context.activate(hotel_id)
            user = await self._users.get_by_email(normalized_email)

        stored_hash = user.password_hash if user is not None else None
        password_is_valid = self._password_hasher.verify(
            command.password, stored_hash or self._dummy_password_hash
        )
        if user is None or stored_hash is None or not password_is_valid or not user.is_active:
            raise InvalidCredentialsError

        now = self._clock.now()
        token = self._token_service.generate()
        await self._sessions.add(
            NewUserSession(
                user_id=user.id,
                token_hash=self._token_service.hash(token),
                created_at=now,
                expires_at=now + self._session_max_lifetime,
                user_agent=command.user_agent,
                ip_address=command.ip_address,
            )
        )
        await self._users.update_last_login(user.id, now)

        return LoginResult(token=token, current_user=GetCurrentUser().execute(user))
