from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from backend.api.access_control import require_module
from backend.api.dependencies import (
    RequestContext,
    get_close_cash_shift,
    get_current_user,
    get_get_cash_shift,
    get_get_current_shift,
    get_list_cash_cuts,
    get_open_cash_shift,
    get_request_context,
)
from backend.api.schemas.cash import (
    CashCutPageResponse,
    CashShiftDetailResponse,
    CashShiftResponse,
    CloseCashShiftRequest,
    OpenCashShiftRequest,
)
from backend.application.cash import (
    CloseCashShift,
    CloseCashShiftCommand,
    GetCashShift,
    GetCurrentShift,
    ListCashCuts,
    OpenCashShift,
    OpenCashShiftCommand,
)
from backend.domain.access import Module
from backend.domain.cash import CashShiftFilters
from backend.domain.pagination import DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE, PageRequest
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


@router.get("/turnos", response_model=CashCutPageResponse)
async def list_cash_cuts(
    list_cash_cuts_use_case: Annotated[ListCashCuts, Depends(get_list_cash_cuts)],
    user: Annotated[User, Depends(get_current_user)],
    user_id: int | None = None,
    location_id: int | None = None,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
) -> CashCutPageResponse:
    """Closed shifts (cuts), the latest first, filtered by user, location and closing day (`from`, `to`). The receptionist only gets their own."""
    result = await list_cash_cuts_use_case.execute(
        CashShiftFilters(
            user_id=user_id, location_id=location_id, date_from=date_from, date_to=date_to
        ),
        PageRequest(page, page_size),
        user,
    )
    return CashCutPageResponse.from_page(result)


@router.get("/turnos/{shift_id}", response_model=CashShiftDetailResponse)
async def get_cash_shift(
    shift_id: int,
    get_cash_shift_use_case: Annotated[GetCashShift, Depends(get_get_cash_shift)],
    user: Annotated[User, Depends(get_current_user)],
) -> CashShiftDetailResponse:
    """The shift with its summary and payments. 403 to a receptionist asking for another user's."""
    return CashShiftDetailResponse.from_detail(
        await get_cash_shift_use_case.execute(shift_id, user)
    )


@router.post("/turnos/{shift_id}/cerrar", response_model=CashShiftDetailResponse)
async def close_cash_shift(
    shift_id: int,
    body: CloseCashShiftRequest,
    close_cash_shift_use_case: Annotated[CloseCashShift, Depends(get_close_cash_shift)],
    user: Annotated[User, Depends(get_current_user)],
    context: Annotated[RequestContext, Depends(get_request_context)],
) -> CashShiftDetailResponse:
    """Makes the cut. 403 if the shift is not the user's, 409 `cash_shift_already_closed`, 422 next to `counted_cash`."""
    detail = await close_cash_shift_use_case.execute(
        CloseCashShiftCommand(
            shift_id=shift_id,
            user_id=user.id,
            counted_cash=body.counted_cash,
            actor=context.actor,
            notes=body.notes,
            ip_address=context.ip_address,
        )
    )
    return CashShiftDetailResponse.from_detail(detail)
