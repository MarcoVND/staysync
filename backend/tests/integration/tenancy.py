"""Two-hotel fixtures data: reusable by every story that needs to prove tenant isolation."""

from dataclasses import dataclass

import httpx

from backend.domain.users import UserRole


@dataclass(frozen=True)
class TenantUser:
    id: int
    email: str
    role: UserRole
    token: str


@dataclass(frozen=True)
class TenantHotel:
    """A hotel with one location and one user (with a session token) for each role."""

    hotel_id: int
    name: str
    slug: str
    location_id: int
    location_name: str
    users: dict[UserRole, TenantUser]

    @property
    def manager(self) -> TenantUser:
        return self.users[UserRole.MANAGER]

    @property
    def identifying_strings(self) -> list[str]:
        """Texts that must never appear in the responses seen by the other hotel."""
        return [
            self.name,
            self.slug,
            self.location_name,
            *(user.email for user in self.users.values()),
        ]


@dataclass(frozen=True)
class TwoHotels:
    a: TenantHotel
    b: TenantHotel


def bearer_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def contains_hotel_id(payload: object, hotel_id: int) -> bool:
    """True if any `hotel_id` field of the JSON payload holds that hotel."""
    if isinstance(payload, dict):
        return any(
            (key == "hotel_id" and value == hotel_id) or contains_hotel_id(value, hotel_id)
            for key, value in payload.items()
        )
    if isinstance(payload, list):
        return any(contains_hotel_id(item, hotel_id) for item in payload)
    return False


def leaked_identifiers(response: httpx.Response, other_hotel: TenantHotel) -> list[str]:
    """Identifiers of `other_hotel` found in the response body (empty means no leak)."""
    leaks = [text for text in other_hotel.identifying_strings if text in response.text]
    try:
        payload = response.json()
    except ValueError:
        return leaks
    if contains_hotel_id(payload, other_hotel.hotel_id):
        leaks.append(f"hotel_id={other_hotel.hotel_id}")
    return leaks
