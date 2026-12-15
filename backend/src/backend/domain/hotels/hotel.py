import re

from backend.domain.errors import InvalidHotelSlugError

DEFAULT_HOTEL_TIMEZONE = "America/Mexico_City"

# Same rule as the CHECK constraint `hotels_slug_format`.
_SLUG_PATTERN = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
MAX_SLUG_LENGTH = 60


def validate_hotel_slug(slug: str) -> str:
    if len(slug) > MAX_SLUG_LENGTH or _SLUG_PATTERN.fullmatch(slug) is None:
        raise InvalidHotelSlugError
    return slug
