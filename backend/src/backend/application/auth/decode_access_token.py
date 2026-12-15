from backend.application.sessions import SessionLifecycle
from backend.domain.errors import InvalidSessionError
from backend.domain.tokens import TokenClaims


class DecodeAccessToken:
    """Validates a hotel access token and says which hotel the request is scoped to.

    Nothing is read from the database: the hotel comes from the signed `hid` claim.
    """

    def __init__(self, lifecycle: SessionLifecycle) -> None:
        self._lifecycle = lifecycle

    def execute(self, token: str) -> TokenClaims:
        claims = self._lifecycle.decode_access_token(token)
        if claims.hotel_id is None:  # pragma: no cover - the token service rejects it first
            raise InvalidSessionError
        return claims
