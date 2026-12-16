from dataclasses import dataclass

MAX_LOCATION_NAME_LENGTH = 80  # column `locations.name`
MAX_LOCATION_ADDRESS_LENGTH = 255  # column `locations.address`


@dataclass(frozen=True, slots=True)
class LocationValues:
    """The editable fields of a location: what is created, what is edited and what the audit log stores."""

    name: str
    address: str
    is_active: bool = True

    def as_audited_fields(self) -> dict[str, object]:
        return {"name": self.name, "address": self.address, "is_active": self.is_active}


@dataclass(frozen=True, slots=True)
class Location:
    """A location of the hotel. `active_rooms_count` is filled by the repository when it lists or loads one."""

    id: int
    name: str
    address: str
    is_active: bool
    active_rooms_count: int = 0

    def values(self) -> LocationValues:
        return LocationValues(self.name, self.address, self.is_active)
