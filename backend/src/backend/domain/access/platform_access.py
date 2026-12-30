from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType

from backend.domain.enums import PlatformRole


class PlatformModule(StrEnum):
    """What the StaySync admin panel offers. Never mixed with the hotels' `Module`."""

    HOTEL_LIST = "hotel_list"
    HOTEL_LIFECYCLE = "hotel_lifecycle"
    MANAGER_INVITATIONS = "manager_invitations"
    SUPPORT_ACCESS = "support_access"
    PLATFORM_TEAM = "platform_team"
    PLATFORM_AUDIT = "platform_audit"


@dataclass(frozen=True, slots=True)
class PlatformRoleAccess:
    modules: tuple[PlatformModule, ...]

    def allows(self, module: PlatformModule) -> bool:
        return module in self.modules


# docs/bdarchitecture.md: `super_admin` does everything `support` does, plus the hotels' lifecycle
# (create, suspend, reactivate, cancel), the StaySync team and the platform audit log.
PLATFORM_ROLE_ACCESS: MappingProxyType[PlatformRole, PlatformRoleAccess] = MappingProxyType(
    {
        PlatformRole.SUPER_ADMIN: PlatformRoleAccess(modules=tuple(PlatformModule)),
        PlatformRole.SUPPORT: PlatformRoleAccess(
            modules=(
                PlatformModule.HOTEL_LIST,
                PlatformModule.MANAGER_INVITATIONS,
                PlatformModule.SUPPORT_ACCESS,
            ),
        ),
    }
)
