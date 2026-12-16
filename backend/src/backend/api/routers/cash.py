from typing import Annotated

from fastapi import APIRouter, Depends, status

from backend.api.access_control import require_module
from backend.api.dependencies import (
    RequestContext,
    get_current_user,
    get_get_current_shift,
    get_open_cash_shift,
    get_request_context,
)
from backend.api.schemas.cash import CashShiftResponse, OpenCashShiftRequest
from backend.application.cash import GetCurrentShift, OpenCashShift, OpenCashShiftCommand
from backend.domain.access import Module
from backend.domain.users import User

# The cash register belongs to the manager and the receptionist (`Module.CASH_REGISTER`).
router = APIRouter(
    prefix="/caja",
    tags=["cash"],
    dependencies=[Depends(require_module(Module.CASH_REGISTER))],
)


@router.post("/turnos", response_model=CashShiftResponse, status_code=status.HTTP_201_CREATED)
async def open_cash_shift(
    body: OpenCashShiftRequest,
    open_cash_shift_use_case: Annotated[OpenCashShift, Depends(get_open_cash_shift)],
    user: Annotated[User, Depends(get_current_user)],
    context: Annotated[RequestContext, Depends(get_request_context)],
) -> CashShiftResponse:
    """Opens the shift of the user. 409 `cash_shift_already_open` carries the one already open."""
    shift = await open_cash_shift_use_case.execute(
        OpenCashShiftCommand(
            user_id=user.id,
            location_id=body.location_id,
            opening_float=body.opening_float,
            actor=context.actor,
            ip_address=context.ip_address,
        )
    )
    return CashShiftResponse.from_shift(shift)


@router.get("/turno-actual", response_model=CashShiftResponse | None)
async def get_current_shift(
    get_current_shift_use_case: Annotated[GetCurrentShift, Depends(get_get_current_shift)],
    user: Annotated[User, Depends(get_current_user)],
) -> CashShiftResponse | None:
    """The open shift of the user, or `null` (200) when the cash register is closed."""
    shift = await get_current_shift_use_case.execute(user.id)
    return CashShiftResponse.from_shift(shift) if shift is not None else None
