from dataclasses import dataclass

from backend.application.passwords.resolve_auth_token import AuthTokenResolver
from backend.domain.enums import AuthTokenPurpose


@dataclass(frozen=True, slots=True)
class AuthTokenSummary:
    """What the page needs to greet the user before they choose a password."""

    purpose: AuthTokenPurpose
    hotel_name: str
    user_full_name: str
    email: str


class DescribeAuthToken:
    def __init__(self, resolver: AuthTokenResolver) -> None:
        self._resolver = resolver

    async def execute(self, raw_token: str) -> AuthTokenSummary:
        resolved = await self._resolver.resolve(raw_token)
        return AuthTokenSummary(
            purpose=resolved.token.purpose,
            hotel_name=resolved.hotel.name,
            user_full_name=resolved.user.full_name,
            email=resolved.user.email,
        )
