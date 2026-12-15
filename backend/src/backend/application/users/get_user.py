from backend.application.shared.require_found import require_found
from backend.application.users.user_detail_loader import UserDetailLoader
from backend.domain.ports import UserRepository
from backend.domain.users import UserDetail


class GetUser:
    def __init__(self, users: UserRepository, detail_loader: UserDetailLoader) -> None:
        self._users = users
        self._detail_loader = detail_loader

    async def execute(self, user_id: int) -> UserDetail:
        # A user of another hotel is hidden by row-level security: it answers 404 like a missing one.
        return await self._detail_loader.load(
            require_found("user", await self._users.get_by_id(user_id))
        )
