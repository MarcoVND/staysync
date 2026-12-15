from backend.application.auth.dto import LoginCommand, SessionResult
from backend.application.auth.get_current_user import GetCurrentUser
from backend.application.auth.login_attempt_limiter import LoginAttemptLimiter
from backend.application.sessions import SessionLifecycle
from backend.domain.enums import LoginScope
from backend.domain.errors import HotelUnavailableError, InvalidCredentialsError
from backend.domain.ports import (
    Clock,
    HotelProfileReader,
    PasswordHasher,
    TenantContext,
    UserRepository,
)
from backend.domain.users import normalize_email


class LoginUser:
    def __init__(
        self,
        users: UserRepository,
        hotels: HotelProfileReader,
        lifecycle: SessionLifecycle,
        tenant_context: TenantContext,
        password_hasher: PasswordHasher,
        limiter: LoginAttemptLimiter,
        clock: Clock,
        dummy_password_hash: str,
    ) -> None:
        self._users = users
        self._hotels = hotels
        self._lifecycle = lifecycle
        self._tenant_context = tenant_context
        self._password_hasher = password_hasher
        self._limiter = limiter
        self._clock = clock
        # Verified when the email is unknown so the response time does not reveal it.
        self._dummy_password_hash = dummy_password_hash

    async def execute(self, command: LoginCommand) -> SessionResult:
        normalized_email = normalize_email(command.email)
        await self._limiter.ensure_allowed(LoginScope.HOTEL, normalized_email, command.ip_address)

        # The hotel of the user is unknown before logging in: find it, then scope the transaction to it.
        hotel_access = await self._users.find_hotel_access_by_email(normalized_email)
        user = None
        if hotel_access is not None:
            await self._tenant_context.activate(hotel_access.hotel_id)
            user = await self._users.get_by_email(normalized_email)

        stored_hash = user.password_hash if user is not None else None
        password_is_valid = self._password_hasher.verify(
            command.password, stored_hash or self._dummy_password_hash
        )
        if user is None or stored_hash is None or not password_is_valid or not user.is_active:
            await self._limiter.record_failure(
                LoginScope.HOTEL, normalized_email, command.ip_address
            )
            raise InvalidCredentialsError
        # Only someone who knows the password is told that the hotel is suspended.
        if hotel_access is None or not hotel_access.status.allows_login:
            raise HotelUnavailableError

        hotel = await self._hotels.get_current()
        if hotel is None:  # pragma: no cover - every hotel is provisioned with its settings
            raise InvalidCredentialsError

        opened = await self._lifecycle.open(
            owner_id=user.id,
            role=user.role.value,
            hotel_id=hotel.id,
            user_agent=command.user_agent,
            ip_address=command.ip_address,
        )
        await self._users.update_last_login(user.id, self._clock.now())
        await self._limiter.clear(LoginScope.HOTEL, normalized_email, command.ip_address)

        return SessionResult(
            tokens=opened.tokens, current_user=GetCurrentUser().execute(user, hotel)
        )
