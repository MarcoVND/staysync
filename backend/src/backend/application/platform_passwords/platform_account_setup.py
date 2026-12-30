from dataclasses import dataclass
from datetime import timedelta

from backend.application.shared.public_links import public_link
from backend.domain.enums import AuthTokenPurpose
from backend.domain.ports import Clock, PlatformAuthTokenRepository, TokenGenerator, TokenHasher
from backend.domain.tokens import NewAuthToken

PLATFORM_SETUP_PATH = "/admin/activar-cuenta"


@dataclass(frozen=True, slots=True)
class PlatformSetupPolicy:
    public_app_url: str
    token_lifetime: timedelta

    def link_for(self, raw_token: str) -> str:
        return public_link(self.public_app_url, PLATFORM_SETUP_PATH, raw_token)


class IssuePlatformSetupLink:
    """Single-use link for a member without a password. Only the hash of its token is stored.

    The first super admin gets it from the console; HU-37 will send it by email to the invited ones.
    """

    def __init__(
        self,
        tokens: PlatformAuthTokenRepository,
        token_generator: TokenGenerator,
        token_hasher: TokenHasher,
        clock: Clock,
        policy: PlatformSetupPolicy,
    ) -> None:
        self._tokens = tokens
        self._token_generator = token_generator
        self._token_hasher = token_hasher
        self._clock = clock
        self._policy = policy

    async def execute(self, user_id: int) -> str:
        now = self._clock.now()
        raw_token = self._token_generator.generate()
        await self._tokens.mark_all_unused_as_used(user_id, now)
        await self._tokens.add(
            NewAuthToken(
                user_id=user_id,
                purpose=AuthTokenPurpose.ACCOUNT_SETUP,
                token_hash=self._token_hasher.hash(raw_token),
                expires_at=now + self._policy.token_lifetime,
            )
        )
        return self._policy.link_for(raw_token)
