from dataclasses import dataclass, field

from backend.domain.enums import PlatformRole

PLATFORM_ROLE_DISPLAY_NAMES = {
    PlatformRole.SUPER_ADMIN: "Super admin",
    PlatformRole.SUPPORT: "Soporte",
}


@dataclass(frozen=True, slots=True)
class PlatformUser:
    """A member of the StaySync team. Never a user of a hotel: they live in different tables."""

    id: int
    full_name: str
    email: str
    role: PlatformRole
    is_active: bool
    mfa_enabled: bool
    password_hash: str | None = field(default=None, repr=False)
    # Encrypted. With `mfa_enabled` false it is a setup in progress, waiting for its first code.
    encrypted_totp_secret: str | None = field(default=None, repr=False)

    @property
    def requires_mfa(self) -> bool:
        """The second factor is mandatory for a super admin and optional for support."""
        return self.role is PlatformRole.SUPER_ADMIN

    @property
    def must_set_up_mfa(self) -> bool:
        return self.requires_mfa and not self.mfa_enabled


@dataclass(frozen=True, slots=True)
class NewPlatformUser:
    """Created without a password: the member defines it with a single-use link."""

    full_name: str
    email: str
    role: PlatformRole
