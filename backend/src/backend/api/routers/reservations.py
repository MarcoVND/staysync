from typing import Annotated

from fastapi import APIRouter, Depends, status

from backend.api.access_control import require_module
from backend.api.dependencies import (
    RequestContext,
    get_create_reservation,
    get_current_user,
    get_list_reservation_emails,
    get_quote_reservation,
    get_request_context,
)
from backend.api.schemas.emails import SentEmailResponse
from backend.api.schemas.reservations import (
    CreatedReservationResponse,
    CreateReservationRequest,
    QuoteReservationRequest,
    ReservationQuoteResponse,
)
from backend.application.emails import ListReservationEmails
from backend.application.reservations import (
    CreateReservation,
    CreateReservationCommand,
    QuoteReservation,
)
from backend.domain.access import Module
from backend.domain.availability import StayRange
from backend.domain.users import User

# Manager and receptionist create reservations.
router = APIRouter(
    prefix="/reservaciones",
    tags=["reservations"],
    dependencies=[Depends(require_module(Module.RESERVATIONS))],
)


@router.post("/cotizar", response_model=ReservationQuoteResponse)
async def quote_reservation(
    body: QuoteReservationRequest,
    quote_reservation_use_case: Annotated[QuoteReservation, Depends(get_quote_reservation)],
) -> ReservationQuoteResponse:
    """Total, deposit and hold of the reservation; 409 `room_not_available` if a room is already taken. Saves nothing."""
    plan = await quote_reservation_use_case.execute(
        StayRange.validated(body.check_in, body.check_out),
        [room.to_request() for room in body.rooms],
    )
    return ReservationQuoteResponse.from_plan(plan)


@router.post("", response_model=CreatedReservationResponse, status_code=status.HTTP_201_CREATED)
async def create_reservation(
    body: CreateReservationRequest,
    create_reservation_use_case: Annotated[CreateReservation, Depends(get_create_reservation)],
    user: Annotated[User, Depends(get_current_user)],
    context: Annotated[RequestContext, Depends(get_request_context)],
) -> CreatedReservationResponse:
    """Creates the reservation «Pendiente de anticipo»; 409 `room_not_available` if a room was taken first."""
    created = await create_reservation_use_case.execute(
        CreateReservationCommand(
            hotel_id=user.hotel_id,
            user_id=user.id,
            stay=StayRange.validated(body.check_in, body.check_out),
            rooms=[room.to_request() for room in body.rooms],
            source=body.source,
            guest_id=body.guest_id,
            new_guest=body.guest.to_values() if body.guest else None,
            ip_address=context.ip_address,
        )
    )
    return CreatedReservationResponse.from_created(created)


@router.get("/{reservation_id}/correos", response_model=list[SentEmailResponse])
async def list_reservation_emails(
    reservation_id: int,
    list_emails_use_case: Annotated[ListReservationEmails, Depends(get_list_reservation_emails)],
) -> list[SentEmailResponse]:
    """The emails tied to the reservation (tab «Correos enviados»), the newest first; 404 if it does not exist."""
    entries = await list_emails_use_case.execute(reservation_id)
    return [SentEmailResponse.from_entry(entry) for entry in entries]
