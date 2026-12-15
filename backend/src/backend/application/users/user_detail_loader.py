from backend.domain.ports import UserAuditTrail
from backend.domain.users import User, UserDetail


class UserDetailLoader:
    """Adds who changed the user last and when: the detail every single-user endpoint answers."""

    def __init__(self, audit_trail: UserAuditTrail) -> None:
        self._audit_trail = audit_trail

    async def load(self, user: User) -> UserDetail:
        return UserDetail(user, await self._audit_trail.last_modification(user.id))
