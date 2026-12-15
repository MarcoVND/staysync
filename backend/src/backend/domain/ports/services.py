from abc import ABC, abstractmethod
from datetime import datetime


class PasswordHasher(ABC):
    @abstractmethod
    def hash(self, password: str) -> str: ...

    @abstractmethod
    def verify(self, password: str, password_hash: str) -> bool: ...


class SessionTokenService(ABC):
    @abstractmethod
    def generate(self) -> str:
        """Create a new random opaque token."""

    @abstractmethod
    def hash(self, token: str) -> str:
        """Deterministic hash of a token, safe to store and index."""


class Clock(ABC):
    @abstractmethod
    def now(self) -> datetime:
        """Current timezone-aware UTC time."""


class DatabaseHealthCheck(ABC):
    @abstractmethod
    async def is_available(self) -> bool:
        """True when the database answers a trivial query; never raises."""
