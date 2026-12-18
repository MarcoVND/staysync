from typing import Annotated

from fastapi import APIRouter, Depends

from backend.api.access_control import require_module
from backend.api.dependencies import get_current_user, get_get_daily_panel
from backend.api.schemas.panel import DailyPanelResponse
from backend.application.panel import GetDailyPanel
from backend.domain.access import Module
from backend.domain.users import User

# The home screen belongs to the manager and the receptionist (`Module.DASHBOARD`).
router = APIRouter(tags=["panel"], dependencies=[Depends(require_module(Module.DASHBOARD))])


@router.get("/panel-del-dia", response_model=DailyPanelResponse)
async def get_daily_panel(
    get_daily_panel_use_case: Annotated[GetDailyPanel, Depends(get_get_daily_panel)],
    user: Annotated[User, Depends(get_current_user)],
    location_id: int | None = None,
) -> DailyPanelResponse:
    """What happens today at the hotel (its time zone); `location_id` narrows it, without it every location.

    `my_cash_shift` is always the shift of the user who asks, `null` when there is none.
    """
    return DailyPanelResponse.from_panel(
        await get_daily_panel_use_case.execute(user.id, location_id)
    )
