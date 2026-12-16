from dataclasses import dataclass
from decimal import Decimal

from backend.domain.enums import RoomCategory

MAX_ROOM_TYPE_NAME_LENGTH = 80  # column `room_types.name`
MAX_ROOM_TYPE_DESCRIPTION_LENGTH = 1000  # the column is `text`; this keeps it a short description
MIN_INCLUDED_CAPACITY = 1
MAX_CAPACITY = 99  # the columns are smallint; no room sleeps more people than this
MONEY_STEP = Decimal("0.01")  # prices have cents: numeric(10,2)
MAX_MONEY = Decimal("99999999.99")


@dataclass(frozen=True, slots=True)
class RoomTypeValues:
    """The editable fields of a room type: what is created, edited and stored in the audit log.

    Prices are `Decimal` with two decimals, never floats.
    """

    name: str
    category: RoomCategory
    description: str | None
    included_capacity: int
    max_capacity: int
    base_price: Decimal
    extra_person_price: Decimal
    is_active: bool = True

    def as_audited_fields(self) -> dict[str, object]:
        return {
            "name": self.name,
            "category": self.category,
            "description": self.description,
            "included_capacity": self.included_capacity,
            "max_capacity": self.max_capacity,
            "base_price": self.base_price,
            "extra_person_price": self.extra_person_price,
            "is_active": self.is_active,
        }


@dataclass(frozen=True, slots=True)
class RoomType:
    """A room type. The room counts are filled by the repository when it lists or loads one."""

    id: int
    name: str
    category: RoomCategory
    description: str | None
    included_capacity: int
    max_capacity: int
    base_price: Decimal
    extra_person_price: Decimal
    is_active: bool
    rooms_count: int = 0
    active_rooms_count: int = 0

    def values(self) -> RoomTypeValues:
        return RoomTypeValues(
            name=self.name,
            category=self.category,
            description=self.description,
            included_capacity=self.included_capacity,
            max_capacity=self.max_capacity,
            base_price=self.base_price,
            extra_person_price=self.extra_person_price,
            is_active=self.is_active,
        )
