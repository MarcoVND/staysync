from abc import ABC, abstractmethod
from collections.abc import Sequence
from datetime import datetime, timedelta

from backend.domain.realtime import RealtimeEvent
from backend.domain.tokens import IssuedToken, TokenClaims, TokenType


class PasswordHasher(ABC):
    @abstractmethod
    def hash(self, password: str) -> str: ...

    @abstractmethod
    def verify(self, password: str, password_hash: str) -> bool: ...


class TokenHasher(ABC):
    @abstractmethod
    def hash(self, token: str) -> str:
        """Deterministic hash of a token, safe to store and index."""


class TokenGenerator(ABC):
    @abstractmethod
    def generate(self) -> str:
        """A new unguessable token for a link sent by email. Store only its hash."""


class TokenService(ABC):
    """Issues and validates the signed tokens. Expiry is checked against the application `Clock`."""

    @abstractmethod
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
        """Sign a token. Raises ValueError if the claims do not fit the type (see `TokenType`)."""

    @abstractmethod
    def decode(self, token: str, expected_type: TokenType) -> TokenClaims:
        """Validate signature, audience of `expected_type` and expiry.

        Raises InvalidSessionError for anything else: tampered, expired, or issued as another type.
        """


class Clock(ABC):
    @abstractmethod
    def now(self) -> datetime:
        """Current timezone-aware UTC time."""


class DatabaseHealthCheck(ABC):
    @abstractmethod
    async def is_available(self) -> bool:
        """True when the database answers a trivial query; never raises."""


class RealtimeEventPublisher(ABC):
    """Tells the open screens of a hotel that something changed (TEC-13 implements the transport)."""

    @abstractmethod
    async def publish(self, events: Sequence[RealtimeEvent]) -> None:
        """Send the events. It runs after the transaction is committed and must never raise."""
