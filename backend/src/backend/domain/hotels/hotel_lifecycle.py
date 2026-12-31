"""The status of a client hotel over time (HU-40): which changes are allowed."""

from types import MappingProxyType

from backend.domain.enums import HotelStatus

MAX_STATUS_REASON_LENGTH = 500

# Trial or active → suspended or cancelled; suspended → active or cancelled; cancelled is final.
ALLOWED_HOTEL_TRANSITIONS: MappingProxyType[HotelStatus, frozenset[HotelStatus]] = MappingProxyType(
    {
        HotelStatus.TRIAL: frozenset({HotelStatus.SUSPENDED, HotelStatus.CANCELLED}),
        HotelStatus.ACTIVE: frozenset({HotelStatus.SUSPENDED, HotelStatus.CANCELLED}),
        HotelStatus.SUSPENDED: frozenset({HotelStatus.ACTIVE, HotelStatus.CANCELLED}),
        HotelStatus.CANCELLED: frozenset(),
    }
)


def can_change_hotel_status(current: HotelStatus, target: HotelStatus) -> bool:
    return target in ALLOWED_HOTEL_TRANSITIONS[current]
