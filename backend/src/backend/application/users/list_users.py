from backend.domain.pagination import Page, PageRequest
from backend.domain.ports import UserRepository
from backend.domain.users import User, UserFilters


class ListUsers:
    def __init__(self, users: UserRepository) -> None:
        self._users = users

    async def execute(self, filters: UserFilters, page_request: PageRequest) -> Page[User]:
        return await self._users.list_page(filters, page_request)
