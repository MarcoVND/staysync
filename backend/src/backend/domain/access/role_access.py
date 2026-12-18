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
    # Read-only catalogs other screens need: the locations (every role, to choose or to show one).
    # Writing them is the manager's `CONFIGURATION`.
    LOCATIONS = "locations"
    # The room type catalog: read by the manager and the receptionist (availability), written
    # with `CONFIGURATION`.
    ROOM_TYPES = "room_types"
    # The room inventory: read by every role (housekeeping works room by room), written with
    # `CONFIGURATION`.
    ROOMS = "rooms"
    # The seasonal rates and the price of a stay: read by the manager and the receptionist (who
    # quotes), written with `CONFIGURATION`.
    SEASONS = "seasons"
    # The hotel policies (deposit, hold time, hours, time zone): read by the manager and the
    # receptionist (who quotes deposits), written with `CONFIGURATION`.
    POLICIES = "policies"
    # The catalog of extra charges: read by the manager and the receptionist (who applies them),
    # written with `CONFIGURATION`.
    EXTRA_CHARGES = "extra_charges"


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
                Module.LOCATIONS,
                Module.ROOM_TYPES,
                Module.ROOMS,
                Module.SEASONS,
                Module.POLICIES,
                Module.EXTRA_CHARGES,
            ),
        ),
        UserRole.RECEPTIONIST: RoleAccess(
            home_module=Module.DASHBOARD,
            modules=(
                Module.DASHBOARD,
                Module.RESERVATIONS,
                Module.FRONT_DESK,
                Module.CASH_REGISTER,
                Module.HOUSEKEEPING,
                Module.LOCATIONS,
                Module.ROOM_TYPES,
                Module.ROOMS,
                Module.SEASONS,
                Module.POLICIES,
                Module.EXTRA_CHARGES,
            ),
        ),
        UserRole.HOUSEKEEPING: RoleAccess(
            home_module=Module.HOUSEKEEPING,
            modules=(Module.HOUSEKEEPING, Module.LOCATIONS, Module.ROOMS),
        ),
    }
)
