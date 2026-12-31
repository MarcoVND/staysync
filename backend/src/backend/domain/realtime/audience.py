from dataclasses import dataclass

from backend.domain.realtime.message import RealtimeMessage
from backend.domain.users import User, UserRole


@dataclass(frozen=True, slots=True)
class RealtimeAudience:
    """Who a connection is: it only receives the events of its hotel.

    The cleaning staff (`location_restricted`) only receives the events that concern their
    location. A cleaning user without location receives none of them (fails closed).
    A personal event (with `user_id`) only reaches its user, and does not look at the location.
    """

    hotel_id: int
    location_restricted: bool = False
    location_id: int | None = None
    user_id: int | None = None

    @classmethod
    def for_user(cls, user: User) -> RealtimeAudience:
        if user.role == UserRole.HOUSEKEEPING:
            return cls(
                user.hotel_id,
                location_restricted=True,
                location_id=user.location_id,
                user_id=user.id,
            )
        return cls(user.hotel_id, user_id=user.id)

    def accepts(self, message: RealtimeMessage) -> bool:
        if message.hotel_id != self.hotel_id:
            return False
        if message.user_id is not None:
            return message.user_id == self.user_id
        if not self.location_restricted:
            return True
        return self.location_id is not None and self.location_id in message.location_ids
