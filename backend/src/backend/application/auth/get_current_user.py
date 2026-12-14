from backend.application.auth.dto import CurrentUserData
from backend.domain.access import ROLE_ACCESS
from backend.domain.users import User


class GetCurrentUser:
    def execute(self, user: User) -> CurrentUserData:
        role_access = ROLE_ACCESS[user.role]
        return CurrentUserData(
            user=user,
            home_module=role_access.home_module,
            modules=role_access.modules,
        )
