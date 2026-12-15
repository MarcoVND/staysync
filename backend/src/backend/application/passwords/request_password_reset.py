from dataclasses import dataclass
from datetime import timedelta

from backend.application.auth.login_attempt_limiter import LoginAttemptLimiter
from backend.application.shared.public_links import public_link
from backend.domain.emails import NewEmail
from backend.domain.enums import AuthTokenPurpose, EmailType, LoginScope
from backend.domain.ports import (
    AuthTokenRepository,
    Clock,
    EmailQueue,
    TenantContext,
    TokenGenerator,
    TokenHasher,
    UserRepository,
)
from backend.domain.tokens import NewAuthToken
from backend.domain.users import normalize_email

RESET_PATH = "/restablecer"
SECONDS_PER_MINUTE = 60
THROTTLE_KEY_PREFIX = "forgot-password:"


@dataclass(frozen=True, slots=True)
class PasswordResetPolicy:
    """Where the recovery link points and how long it works."""

    public_app_url: str
    token_lifetime: timedelta

    def link_for(self, raw_token: str) -> str:
        return public_link(self.public_app_url, RESET_PATH, raw_token)

    @property
    def lifetime_minutes(self) -> int:
        return int(self.token_lifetime.total_seconds() // SECONDS_PER_MINUTE)


class RequestPasswordReset:
    """Sends a recovery link to the email if, and only if, it belongs to a user who may use it.

    The caller answers the same 202 whatever happens here; nothing in the result tells whether the
    account exists. The link is created for an active user of a hotel in trial or active status.
    A user who has not defined a password yet (pending activation) gets a reset link too: setting
    the password through it activates the account just like the invitation would.

    Requests are limited per email and IP with the login attempt limiter, under a key that cannot
    collide with a real login key (a hash of the email behind a prefix). Every request counts,
    whether or not the account exists, so the limit says nothing about the account either.
    """

    def __init__(
        self,
        users: UserRepository,
        tokens: AuthTokenRepository,
        tenant_context: TenantContext,
        email_queue: EmailQueue,
        token_generator: TokenGenerator,
        token_hasher: TokenHasher,
        limiter: LoginAttemptLimiter,
        clock: Clock,
        policy: PasswordResetPolicy,
    ) -> None:
        self._users = users
        self._tokens = tokens
        self._tenant_context = tenant_context
        self._email_queue = email_queue
        self._token_generator = token_generator
        self._token_hasher = token_hasher
        self._limiter = limiter
        self._clock = clock
        self._policy = policy

    async def execute(self, email: str, ip_address: str | None) -> None:
        normalized_email = normalize_email(email)
        throttle_key = THROTTLE_KEY_PREFIX + self._token_hasher.hash(normalized_email)
        await self._limiter.ensure_allowed(LoginScope.HOTEL, throttle_key, ip_address)
        await self._limiter.record_failure(LoginScope.HOTEL, throttle_key, ip_address)

        # Same work for every email: the token is generated and hashed even when it will not be used.
        raw_token = self._token_generator.generate()
        token_hash = self._token_hasher.hash(raw_token)

        hotel_access = await self._users.find_hotel_access_by_email(normalized_email)
        if hotel_access is None or not hotel_access.status.allows_login:
            return
        await self._tenant_context.activate(hotel_access.hotel_id)
        user = await self._users.get_by_email(normalized_email)
        if user is None or not user.is_active:
            return

        now = self._clock.now()
        await self._tokens.mark_unused_as_used(user.id, AuthTokenPurpose.PASSWORD_RESET, now)
        await self._tokens.add(
            NewAuthToken(
                user_id=user.id,
                purpose=AuthTokenPurpose.PASSWORD_RESET,
                token_hash=token_hash,
                expires_at=now + self._policy.token_lifetime,
            )
        )
        await self._email_queue.enqueue(
            NewEmail(
                email_type=EmailType.PASSWORD_RESET,
                recipient_email=user.email,
                template_data={
                    "full_name": user.full_name,
                    "reset_link": self._policy.link_for(raw_token),
                    "expires_in_minutes": self._policy.lifetime_minutes,
                },
                user_id=user.id,
            )
        )
