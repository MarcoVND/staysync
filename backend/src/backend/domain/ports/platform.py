"""Ports of the StaySync admin panel (HU-34, HU-36)."""

from abc import ABC, abstractmethod
from datetime import datetime

from backend.domain.platform_users import NewPlatformUser, PlatformUser
from backend.domain.tokens import AuthToken, NewAuthToken


class PlatformUserRepository(ABC):
    @abstractmethod
    async def get_by_id(self, user_id: int) -> PlatformUser | None: ...

    @abstractmethod
    async def get_by_email(self, normalized_email: str) -> PlatformUser | None: ...

    @abstractmethod
    async def add(self, new_user: NewPlatformUser) -> PlatformUser: ...

    @abstractmethod
    async def has_active_super_admin(self) -> bool: ...

    @abstractmethod
    async def update_last_login(self, user_id: int, logged_in_at: datetime) -> None: ...

    @abstractmethod
    async def set_password_hash(self, user_id: int, password_hash: str) -> None: ...

    @abstractmethod
    async def store_pending_totp_secret(self, user_id: int, encrypted_secret: str) -> bool:
        """Start a setup, replacing any unfinished one. False if the second factor is already on."""

    @abstractmethod
    async def enable_mfa(self, user_id: int, encrypted_secret: str, timecode: int) -> bool:
        """Turn the second factor on if `encrypted_secret` still is the pending one.

        `timecode` is the interval of the code that proved it, so that code cannot be used again.
        """

    @abstractmethod
    async def accept_timecode(self, user_id: int, timecode: int) -> bool:
        """Atomically remember the interval of an accepted code. False if it was already used."""

    @abstractmethod
    async def disable_mfa(self, user_id: int) -> None:
        """Turn the second factor off and erase its secret."""


class PlatformAuthTokenRepository(ABC):
    """Single-use links of the StaySync team (`platform_auth_tokens`)."""

    @abstractmethod
    async def add(self, new_token: NewAuthToken) -> None: ...

    @abstractmethod
    async def get_by_hash(self, token_hash: str) -> AuthToken | None: ...

    @abstractmethod
    async def mark_as_used(self, token_id: int, used_at: datetime) -> bool:
        """Set `used_at` only if it was still unused; False means someone else used it first."""

    @abstractmethod
    async def mark_all_unused_as_used(self, user_id: int, used_at: datetime) -> int: ...


class TotpService(ABC):
    """Time-based one-time codes of 6 digits (RFC 6238)."""

    @abstractmethod
    def generate_secret(self) -> str: ...

    @abstractmethod
    def provisioning_uri(self, secret: str, account_name: str) -> str:
        """The `otpauth://` URL that authenticator apps read from the QR code."""

    @abstractmethod
    def matching_timecode(self, secret: str, code: str, at: datetime) -> int | None:
        """Interval the code belongs to (the current one or a neighbour), or None if it is wrong."""


class SecretCipher(ABC):
    """Encrypts secrets that must be read back (unlike passwords, which are hashed)."""

    @abstractmethod
    def encrypt(self, plain_text: str) -> str: ...

    @abstractmethod
    def decrypt(self, cipher_text: str) -> str: ...
