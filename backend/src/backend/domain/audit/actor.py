from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class AuditActor:
    """Who performed an operation: a hotel user, a StaySync team member or the system (neither id)."""

    user_id: int | None = None
    platform_user_id: int | None = None

    def __post_init__(self) -> None:
        if self.user_id is not None and self.platform_user_id is not None:
            raise ValueError(
                "An audit actor is a hotel user, a platform member or the system, never two."
            )

    @classmethod
    def hotel_user(cls, user_id: int) -> AuditActor:
        return cls(user_id=user_id)

    @classmethod
    def platform_member(cls, platform_user_id: int) -> AuditActor:
        return cls(platform_user_id=platform_user_id)

    @classmethod
    def system(cls) -> AuditActor:
        return cls()

    @property
    def is_system(self) -> bool:
        return self.user_id is None and self.platform_user_id is None
