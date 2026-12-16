from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from backend.api.access_control import require_module
from backend.api.dependencies import (
    RequestContext,
    get_create_guest,
    get_get_guest,
    get_request_context,
    get_search_guests,
    get_update_guest,
)
from backend.api.schemas.guests import (
    GuestDetailResponse,
    GuestReservationResponse,
    GuestResponse,
    NewGuestRequest,
    UpdateGuestRequest,
)
from backend.application.guests import (
    CreateGuest,
    CreateGuestCommand,
    GetGuest,
    GuestDetail,
    SearchGuests,
    UpdateGuest,
    UpdateGuestCommand,
)
from backend.domain.access import Module
from backend.domain.guests import MAX_SEARCH_RESULTS

# The guest catalog belongs to whoever manages reservations (manager and receptionist).
router = APIRouter(
    prefix="/huespedes",
    tags=["guests"],
    dependencies=[Depends(require_module(Module.RESERVATIONS))],
)


def _detail_response(detail: GuestDetail) -> GuestDetailResponse:
    return GuestDetailResponse(
        **GuestResponse.from_guest(detail.guest).model_dump(),
        reservations=[
            GuestReservationResponse.from_reservation(reservation)
            for reservation in detail.reservations
        ],
    )


@router.get("", response_model=list[GuestResponse])
async def search_guests(
    search_guests_use_case: Annotated[SearchGuests, Depends(get_search_guests)],
    q: str | None = None,
    limit: Annotated[int, Query(ge=1, le=MAX_SEARCH_RESULTS)] = MAX_SEARCH_RESULTS,
) -> list[GuestResponse]:
    """Guests whose name, phone or email contain every word of `q`, ignoring case and accents."""
    guests = await search_guests_use_case.execute(q, limit)
    return [GuestResponse.from_guest(guest) for guest in guests]


@router.post("", response_model=GuestResponse, status_code=status.HTTP_201_CREATED)
async def create_guest(
    body: NewGuestRequest,
    create_guest_use_case: Annotated[CreateGuest, Depends(get_create_guest)],
    context: Annotated[RequestContext, Depends(get_request_context)],
) -> GuestResponse:
    guest = await create_guest_use_case.execute(
        CreateGuestCommand(
            values=body.to_values(), actor=context.actor, ip_address=context.ip_address
        )
    )
    return GuestResponse.from_guest(guest)


@router.get("/{guest_id}", response_model=GuestDetailResponse)
async def get_guest(
    guest_id: int, get_guest_use_case: Annotated[GetGuest, Depends(get_get_guest)]
) -> GuestDetailResponse:
    """A guest with the history of their reservations."""
    return _detail_response(await get_guest_use_case.execute(guest_id))


@router.patch("/{guest_id}", response_model=GuestResponse)
async def update_guest(
    guest_id: int,
    body: UpdateGuestRequest,
    update_guest_use_case: Annotated[UpdateGuest, Depends(get_update_guest)],
    context: Annotated[RequestContext, Depends(get_request_context)],
) -> GuestResponse:
    command = UpdateGuestCommand(
        guest_id=guest_id,
        actor=context.actor,
        ip_address=context.ip_address,
        **body.sent_changes(),  # type: ignore[arg-type]
    )
    return GuestResponse.from_guest(await update_guest_use_case.execute(command))
