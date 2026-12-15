from dataclasses import dataclass
from datetime import datetime, timedelta

from backend.application.shared.public_links import public_link
from backend.domain.emails import NewEmail
from backend.domain.enums import AuthTokenPurpose, EmailType
from backend.domain.ports import (
    AuthTokenRepository,
    Clock,
    EmailQueue,
    TokenGenerator,
    TokenHasher,
)
from backend.domain.tokens import NewAuthToken
from backend.domain.users import ROLE_DISPLAY_NAMES, User

SETUP_PATH = "/activar-cuenta"
SECONDS_PER_HOUR = 3600


@dataclass(frozen=True, slots=True)
class AccountSetupPolicy:
    """Where the link points and how long it works."""

    public_app_url: str
    token_lifetime: timedelta

    def link_for(self, raw_token: str) -> str:
        return public_link(self.public_app_url, SETUP_PATH, raw_token)

    @property
    def lifetime_hours(self) -> int:
        return int(self.token_lifetime.total_seconds() // SECONDS_PER_HOUR)


class AccountSetupInvitation:
    """Gives a user without a password a link to define it: a token, and the email that carries it.

    Used by the creation of a user and by the resend. It runs inside the transaction of the caller,
    so the token and the email exist together or not at all. Only the hash of the token is stored;
    the raw token lives in the email's secret `setup_link`, which the worker erases once sent.
    """

    def __init__(
        self,
        tokens: AuthTokenRepository,
        token_generator: TokenGenerator,
        token_hasher: TokenHasher,
        email_queue: EmailQueue,
        clock: Clock,
        policy: AccountSetupPolicy,
    ) -> None:
        self._tokens = tokens
        self._token_generator = token_generator
        self._token_hasher = token_hasher
        self._email_queue = email_queue
        self._clock = clock
        self._policy = policy

    async def send(self, user: User) -> datetime:
        """Invalidate the unused links of the user, issue a new one and queue its email.

        Returns when the new link expires. The email carries the hotel name as its brand: the worker
        renders every hotel email under the name of the hotel of the row.
        """
        now = self._clock.now()
        expires_at = now + self._policy.token_lifetime
        raw_token = self._token_generator.generate()

        await self._tokens.mark_unused_as_used(user.id, AuthTokenPurpose.ACCOUNT_SETUP, now)
        await self._tokens.add(
            NewAuthToken(
                user_id=user.id,
                purpose=AuthTokenPurpose.ACCOUNT_SETUP,
                token_hash=self._token_hasher.hash(raw_token),
                expires_at=expires_at,
            )
        )
        await self._email_queue.enqueue(
            NewEmail(
                email_type=EmailType.ACCOUNT_SETUP,
                recipient_email=user.email,
                template_data={
                    "full_name": user.full_name,
                    "role_name": ROLE_DISPLAY_NAMES[user.role],
                    "setup_link": self._policy.link_for(raw_token),
                    "expires_in_hours": self._policy.lifetime_hours,
                },
                user_id=user.id,
            )
        )
        return expires_at
