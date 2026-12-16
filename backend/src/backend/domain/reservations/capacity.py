from backend.domain.errors import FieldValidationError
from backend.domain.room_types import RoomType


def extra_persons(room_type: RoomType, guests: int) -> int:
    """People above the capacity included in the price: each pays the extra person rate."""
    return max(0, guests - room_type.included_capacity)


def ensure_guests_fit(room_type: RoomType, room_code: str, guests: int) -> None:
    """The people may exceed the included capacity (they pay extra) but never the maximum one."""
    if guests > room_type.max_capacity:
        raise FieldValidationError(
            "guests",
            f"La habitación {room_code} admite máximo {room_type.max_capacity} personas",
        )
