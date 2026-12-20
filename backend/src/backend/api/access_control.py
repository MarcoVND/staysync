"""Declarative route protection: every hotel route declares who may call it.

    @router.get("/reports", dependencies=[Depends(require_module(Module.REPORTS))])
    @router.get("/me", dependencies=[Depends(require_authenticated_role())])

Both build on the single `ROLE_ACCESS` matrix of the domain. A test walks every route and fails if a
non-public one has no guard, so a forgotten permission cannot reach production.
"""

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends

from backend.api.dependencies import get_current_user
from backend.domain.access import ROLE_ACCESS, Module
from backend.domain.errors import ModuleAccessDeniedError
from backend.domain.users import User, UserRole


@dataclass(frozen=True, slots=True)
class AccessGuard:
    """Route dependency: 401 without a valid session, 403 if the role lacks `module`.

    `module=None` means any authenticated role (for routes that belong to every user, like `/me`).
    """

    module: Module | None

    async def __call__(self, user: Annotated[User, Depends(get_current_user)]) -> User:
        if self.module is not None and not ROLE_ACCESS[user.role].allows(self.module):
            raise ModuleAccessDeniedError
        return user


def require_module(module: Module) -> AccessGuard:
    return AccessGuard(module)


def require_authenticated_role() -> AccessGuard:
    return AccessGuard(None)


async def require_housekeeping_staff(user: Annotated[User, Depends(get_current_user)]) -> User:
    """403 unless the user is cleaning staff: the screens of the employee's own tasks (HU-26).

    The `housekeeping` module is also in the manager's and the receptionist's matrix, but these routes work
    with the employee's own location and tasks, so they only open to the role itself; the front desk
    shares the work out from `/limpieza`.
    """
    if user.role is not UserRole.HOUSEKEEPING:
        raise ModuleAccessDeniedError
    return user
