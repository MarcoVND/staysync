from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType

from backend.domain.users.user import UserRole


class Module(StrEnum):
    DASHBOARD = "dashboard"
    RESERVATIONS = "reservations"
    FRONT_DESK = "front_desk"
    CASH_REGISTER = "cash_register"
    HOUSEKEEPING = "housekeeping"
    REPORTS = "reports"
    CONFIGURATION = "configuration"
    USERS = "users"


@dataclass(frozen=True, slots=True)
class RoleAccess:
    home_module: Module
    modules: tuple[Module, ...]

    def allows(self, module: Module) -> bool:
        return module in self.modules


ROLE_ACCESS: MappingProxyType[UserRole, RoleAccess] = MappingProxyType(
    {
        UserRole.MANAGER: RoleAccess(
            home_module=Module.DASHBOARD,
            modules=(
                Module.DASHBOARD,
                Module.RESERVATIONS,
                Module.FRONT_DESK,
                Module.CASH_REGISTER,
                Module.HOUSEKEEPING,
                Module.REPORTS,
                Module.CONFIGURATION,
                Module.USERS,
            ),
        ),
        UserRole.RECEPTIONIST: RoleAccess(
            home_module=Module.RESERVATIONS,
            modules=(
                Module.RESERVATIONS,
                Module.FRONT_DESK,
                Module.CASH_REGISTER,
                Module.HOUSEKEEPING,
            ),
        ),
        UserRole.HOUSEKEEPING: RoleAccess(
            home_module=Module.HOUSEKEEPING,
            modules=(Module.HOUSEKEEPING,),
        ),
    }
)
