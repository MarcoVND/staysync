import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt

from backend.domain.errors import InvalidSessionError
from backend.domain.ports import Clock, TokenService
from backend.domain.tokens import SUPPORT_TOKEN_MAX_LIFETIME, IssuedToken, TokenClaims, TokenType

ALGORITHM = "HS256"
REQUIRED_CLAIMS = ["sub", "sid", "role", "iat", "exp", "jti", "aud"]

# One audience per token type: a token is never accepted where another type is expected.
AUDIENCES: dict[TokenType, str] = {
    TokenType.HOTEL_ACCESS: "staysync-hotel",
    TokenType.HOTEL_REFRESH: "staysync-hotel-refresh",
    TokenType.PLATFORM_ACCESS: "staysync-platform",
    TokenType.PLATFORM_REFRESH: "staysync-platform-refresh",
    TokenType.PLATFORM_MFA_CHALLENGE: "staysync-platform-mfa",
    TokenType.PLATFORM_MFA_SETUP: "staysync-platform-mfa-setup",
    TokenType.SUPPORT_ACCESS: "staysync-support",
}


@dataclass(frozen=True, slots=True)
class TokenSecrets:
    """Signing key of each family of tokens. Access and refresh tokens of a panel share its key."""

    hotel: str
    platform: str
    support: str

    def for_type(self, token_type: TokenType) -> str:
        if token_type in {TokenType.HOTEL_ACCESS, TokenType.HOTEL_REFRESH}:
            return self.hotel
        if token_type.belongs_to_platform:
            return self.platform
        return self.support


class JwtTokenService(TokenService):
    """HS256 JWTs with the claims `sub`, `sid`, `hid`, `role`, `iat`, `exp`, `jti` (and `ro`).

    PyJWT checks the signature, the algorithm and the audience; the expiry is checked here against
    the application `Clock`, so tests (and any other clock) decide what "now" is.
    """

    def __init__(self, secrets: TokenSecrets, clock: Clock) -> None:
        self._secrets = secrets
        self._clock = clock

    def issue(
        self,
        token_type: TokenType,
        *,
        user_id: int,
        session_id: int,
        role: str,
        hotel_id: int | None,
        issued_at: datetime,
        lifetime: timedelta,
    ) -> IssuedToken:
        if token_type.belongs_to_hotel != (hotel_id is not None):
            raise ValueError(f"hotel_id does not fit a {token_type.value} token")
        if lifetime <= timedelta(0):
            raise ValueError("A token must expire after it is issued")
        if token_type is TokenType.SUPPORT_ACCESS and lifetime > SUPPORT_TOKEN_MAX_LIFETIME:
            raise ValueError("A support token lasts at most 60 minutes")

        expires_at = issued_at + lifetime
        payload: dict[str, object] = {
            "sub": str(user_id),
            "sid": session_id,
            "role": role,
            "iat": int(issued_at.timestamp()),
            "exp": int(expires_at.timestamp()),
            "jti": uuid.uuid4().hex,
            "aud": AUDIENCES[token_type],
        }
        if hotel_id is not None:
            payload["hid"] = hotel_id
        if token_type is TokenType.SUPPORT_ACCESS:
            payload["ro"] = True  # support sessions can only read
        value = jwt.encode(payload, self._secrets.for_type(token_type), algorithm=ALGORITHM)
        return IssuedToken(value=value, expires_at=expires_at)

    def decode(self, token: str, expected_type: TokenType) -> TokenClaims:
        try:
            payload = jwt.decode(
                token,
                self._secrets.for_type(expected_type),
                algorithms=[ALGORITHM],
                audience=AUDIENCES[expected_type],
                options={
                    "require": REQUIRED_CLAIMS,
                    "verify_exp": False,  # checked below against the application clock
                    "verify_iat": False,
                },
            )
            claims = self._claims_from(payload, expected_type)
        except (jwt.InvalidTokenError, KeyError, TypeError, ValueError) as error:
            raise InvalidSessionError from error
        if self._clock.now() >= claims.expires_at:
            raise InvalidSessionError
        return claims

    @staticmethod
    def _claims_from(payload: dict[str, object], token_type: TokenType) -> TokenClaims:
        hotel_id = payload.get("hid")
        if token_type.belongs_to_hotel != (hotel_id is not None):
            raise ValueError("Unexpected hotel claim")
        if not isinstance(hotel_id, int | None) or not isinstance(payload["sid"], int):
            raise TypeError("Malformed claims")
        return TokenClaims(
            token_type=token_type,
            user_id=int(str(payload["sub"])),
            session_id=payload["sid"],
            hotel_id=hotel_id,
            role=str(payload["role"]),
            issued_at=datetime.fromtimestamp(int(str(payload["iat"])), UTC),
            expires_at=datetime.fromtimestamp(int(str(payload["exp"])), UTC),
            token_id=str(payload["jti"]),
            read_only=payload.get("ro") is True,
        )
