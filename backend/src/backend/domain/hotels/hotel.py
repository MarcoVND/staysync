import re
from dataclasses import dataclass

from backend.domain.enums import HotelStatus
from backend.domain.errors import InvalidHotelSlugError

DEFAULT_HOTEL_TIMEZONE = "America/Mexico_City"

# Same rule as the CHECK constraint `hotels_slug_format`.
_SLUG_PATTERN = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
MAX_SLUG_LENGTH = 60


def validate_hotel_slug(slug: str) -> str:
    if len(slug) > MAX_SLUG_LENGTH or _SLUG_PATTERN.fullmatch(slug) is None:
        raise InvalidHotelSlugError
    return slug


@dataclass(frozen=True, slots=True)
class HotelProfile:
    """What the session needs to know about a hotel: its name, time zone and whether it may be used."""

    id: int
    name: str
    timezone: str
    status: HotelStatus

    @property
    def is_available(self) -> bool:
        return self.status.allows_login


@dataclass(frozen=True, slots=True)
class HotelAccess:
    """Result of looking up the hotel of an email before logging in."""

    hotel_id: int
    status: HotelStatus


@dataclass(frozen=True, slots=True)
class ActiveHotel:
    """A hotel that background jobs must serve."""

    id: int
    timezone: str
