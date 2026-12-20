from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from backend.api.access_control import require_module
from backend.api.dependencies import (
    RequestContext,
    get_add_reservation_charge,
    get_cancel_reservation,
    get_check_in_reservation,
    get_check_out_reservation,
    get_create_reservation,
    get_current_user,
    get_get_account_statement,
    get_get_rescheduling_window,
    get_get_reservation,
    get_list_reservation_charges,
    get_list_reservation_emails,
    get_list_reservation_status_history,
    get_list_reservations,
    get_mark_reservation_no_show,
    get_modify_reservation,
    get_quote_check_in,
    get_quote_reschedule,
    get_quote_reservation,
    get_quote_stay_change,
    get_realtime_event_publisher,
    get_request_context,
    get_reschedule_reservation,
    get_rollback_reservation_status,
)
from backend.api.schemas.check_in import (
    CheckedInResponse,
    CheckInQuoteResponse,
    CheckInRequest,
    QuoteCheckInRequest,
)
from backend.api.schemas.check_out import AccountStatementResponse, CheckedOutResponse
from backend.api.schemas.emails import SentEmailResponse
from backend.api.schemas.reservation_charges import (
    AddReservationChargeRequest,
    ReservationChargeResponse,
)
from backend.api.schemas.reservation_details import (
    CancelReservationRequest,
    MarkNoShowRequest,
    ReservationClosedResponse,
    ReservationDetailResponse,
    ReservationPageResponse,
    RollbackStatusRequest,
    StatusChangeResponse,
)
from backend.api.schemas.reservations import (
    CreatedReservationResponse,
    CreateReservationRequest,
    ModifiedReservationResponse,
    QuoteReservationRequest,
    ReschedulingWindowResponse,
    ReservationQuoteResponse,
    StayChangeQuoteResponse,
)
from backend.application.emails import ListReservationEmails
from backend.application.reservations import (
    AddReservationCharge,
    CancelReservation,
    CancelReservationCommand,
    CheckInReservation,
    CheckOutCommand,
    CheckOutReservation,
    CreateReservation,
    CreateReservationCommand,
    GetAccountStatement,
    GetReschedulingWindow,
    GetReservation,
    ListReservationCharges,
    ListReservations,
    ListReservationStatusHistory,
    MarkNoShowCommand,
    MarkReservationNoShow,
    ModifyReservation,
    ModifyReservationCommand,
    QuoteCheckIn,
    QuoteReschedule,
    QuoteReservation,
    QuoteStayChange,
    RescheduleReservation,
    RescheduleReservationCommand,
    RollbackReservationStatus,
    RollbackStatusCommand,
)
from backend.domain.access import Module
from backend.domain.availability import StayRange
from backend.domain.enums import ReservationStatus, RoomStatus
from backend.domain.errors import FieldValidationError
from backend.domain.guests.search import search_terms
from backend.domain.pagination import DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE, PageRequest
from backend.domain.ports import RealtimeEventPublisher
from backend.domain.realtime import RealtimeEvent
from backend.domain.reservations import ReservationFilters, ReservationSort
from backend.domain.users import User

# Manager and receptionist create reservations.
router = APIRouter(
    prefix="/reservaciones",
    tags=["reservations"],
    dependencies=[Depends(require_module(Module.RESERVATIONS))],
)


@router.get("", response_model=ReservationPageResponse)
async def list_reservations(
    list_reservations_use_case: Annotated[ListReservations, Depends(get_list_reservations)],
    status_filter: Annotated[list[ReservationStatus] | None, Query(alias="status")] = None,
    date_from: date | None = None,
    date_to: date | None = None,
    location_id: int | None = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    sort: ReservationSort = ReservationSort.CHECK_IN,
    descending: bool = True,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
) -> ReservationPageResponse:
    """Reservations filtered by status (repeatable), stays overlapping `date_from`-`date_to`, location and `q` (folio, guest name or phone, ignoring accents)."""
    if date_from is not None and date_to is not None and date_to < date_from:
        raise FieldValidationError("date_to", "La fecha final no puede ser anterior a la inicial")
    result = await list_reservations_use_case.execute(
        ReservationFilters(
            statuses=frozenset(status_filter or ()),
            date_from=date_from,
            date_to=date_to,
            location_id=location_id,
            search_terms=search_terms(q),
            sort=sort,
            descending=descending,
        ),
        PageRequest(page, page_size),
    )
    return ReservationPageResponse.from_page(result)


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
    publisher: Annotated[RealtimeEventPublisher, Depends(get_realtime_event_publisher)],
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
    await publisher.publish(
        [RealtimeEvent.reservation_changed(user.hotel_id, created.id, created.status)]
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


@router.get("/{reservation_id}", response_model=ReservationDetailResponse)
async def get_reservation(
    reservation_id: int,
    get_reservation_use_case: Annotated[GetReservation, Depends(get_get_reservation)],
) -> ReservationDetailResponse:
    """The reservation with its rooms, account, payments and `allowed_actions` of its status; 404 if it does not exist."""
    return ReservationDetailResponse.from_view(
        await get_reservation_use_case.execute(reservation_id)
    )


@router.get("/{reservation_id}/historial", response_model=list[StatusChangeResponse])
async def list_reservation_status_history(
    reservation_id: int,
    history_use_case: Annotated[
        ListReservationStatusHistory, Depends(get_list_reservation_status_history)
    ],
) -> list[StatusChangeResponse]:
    """Every status change, the oldest first; without author means «Sistema»."""
    return [
        StatusChangeResponse.from_change(change)
        for change in await history_use_case.execute(reservation_id)
    ]


@router.post("/{reservation_id}/regresar-estado", response_model=ReservationDetailResponse)
async def rollback_reservation_status(
    reservation_id: int,
    body: RollbackStatusRequest,
    rollback_use_case: Annotated[
        RollbackReservationStatus, Depends(get_rollback_reservation_status)
    ],
    get_reservation_use_case: Annotated[GetReservation, Depends(get_get_reservation)],
    publisher: Annotated[RealtimeEventPublisher, Depends(get_realtime_event_publisher)],
    user: Annotated[User, Depends(get_current_user)],
    context: Annotated[RequestContext, Depends(get_request_context)],
) -> ReservationDetailResponse:
    """Back to the immediate previous status with `confirmed: true` and a reason; 409 `invalid_status_rollback` otherwise."""
    freed_room_ids = await rollback_use_case.execute(
        RollbackStatusCommand(
            user_id=user.id,
            reservation_id=reservation_id,
            to_status=body.to_status,
            reason=body.reason,
            confirmed=body.confirmed,
            ip_address=context.ip_address,
        )
    )
    view = await get_reservation_use_case.execute(reservation_id)
    await publisher.publish(
        [
            RealtimeEvent.reservation_changed(user.hotel_id, reservation_id, view.detail.status),
            # Back from «En estancia» the occupied rooms are «Disponible» again.
            *(
                RealtimeEvent.room_status_changed(user.hotel_id, room_id, RoomStatus.AVAILABLE)
                for room_id in freed_room_ids
            ),
        ]
    )
    return ReservationDetailResponse.from_view(view)


@router.post("/{reservation_id}/cancelar", response_model=ReservationClosedResponse)
async def cancel_reservation(
    reservation_id: int,
    body: CancelReservationRequest,
    cancel_use_case: Annotated[CancelReservation, Depends(get_cancel_reservation)],
    get_reservation_use_case: Annotated[GetReservation, Depends(get_get_reservation)],
    publisher: Annotated[RealtimeEventPublisher, Depends(get_realtime_event_publisher)],
    user: Annotated[User, Depends(get_current_user)],
    context: Annotated[RequestContext, Depends(get_request_context)],
) -> ReservationClosedResponse:
    """Cancels at the guest's request (needs `confirmed: true`, optional `reason`): frees the rooms, keeps the payments, emails the guest.

    409 `reservation_not_cancellable` unless it is «Pendiente de anticipo» or «Confirmada».
    """
    cancelled = await cancel_use_case.execute(
        CancelReservationCommand(
            user_id=user.id,
            reservation_id=reservation_id,
            reason=body.reason,
            confirmed=body.confirmed,
            ip_address=context.ip_address,
        )
    )
    view = await get_reservation_use_case.execute(reservation_id)
    await publisher.publish(
        [RealtimeEvent.reservation_changed(user.hotel_id, reservation_id, view.detail.status)]
    )
    return ReservationClosedResponse(
        reservation=ReservationDetailResponse.from_view(view),
        guest_notified=cancelled.guest_notified,
    )


@router.post("/{reservation_id}/no-show", response_model=ReservationClosedResponse)
async def mark_reservation_no_show(
    reservation_id: int,
    body: MarkNoShowRequest,
    no_show_use_case: Annotated[MarkReservationNoShow, Depends(get_mark_reservation_no_show)],
    get_reservation_use_case: Annotated[GetReservation, Depends(get_get_reservation)],
    publisher: Annotated[RealtimeEventPublisher, Depends(get_realtime_event_publisher)],
    user: Annotated[User, Depends(get_current_user)],
    context: Annotated[RequestContext, Depends(get_request_context)],
) -> ReservationClosedResponse:
    """Marks a «Confirmada» reservation as No-show (needs `confirmed: true`): frees the rooms, keeps the payments, no email.

    409 `no_show_not_allowed` if it is not «Confirmada», 409 `no_show_too_early` before the check-in day of the hotel.
    """
    await no_show_use_case.execute(
        MarkNoShowCommand(
            user_id=user.id,
            reservation_id=reservation_id,
            confirmed=body.confirmed,
            ip_address=context.ip_address,
        )
    )
    view = await get_reservation_use_case.execute(reservation_id)
    await publisher.publish(
        [RealtimeEvent.reservation_changed(user.hotel_id, reservation_id, view.detail.status)]
    )
    return ReservationClosedResponse(
        reservation=ReservationDetailResponse.from_view(view), guest_notified=False
    )


@router.post("/{reservation_id}/cotizar-cambio", response_model=StayChangeQuoteResponse)
async def quote_stay_change(
    reservation_id: int,
    body: QuoteReservationRequest,
    quote_use_case: Annotated[QuoteStayChange, Depends(get_quote_stay_change)],
) -> StayChangeQuoteResponse:
    """Previous total, new total, difference and new deposit of changing the stay; saves nothing.

    409 `room_not_available` if a room is taken, 409 `reservation_not_modifiable` if the status
    does not allow it, 422 `total_below_paid` if the new total is lower than what was paid.
    """
    quote = await quote_use_case.execute(
        reservation_id,
        StayRange.validated(body.check_in, body.check_out),
        [room.to_request() for room in body.rooms],
    )
    return StayChangeQuoteResponse.from_quote(quote)


@router.get("/{reservation_id}/vigencia", response_model=ReschedulingWindowResponse)
async def get_rescheduling_window(
    reservation_id: int,
    window_use_case: Annotated[GetReschedulingWindow, Depends(get_get_rescheduling_window)],
) -> ReschedulingWindowResponse:
    """The deadline of the deposit validity (counted from `confirmed_at` in the hotel's time zone) and the dates allowed.

    The last night of the new stay cannot be after `deadline`: `latest_check_out` is the day after it.
    `is_within_validity` is false once today is past the deadline. 409 `reservation_not_reschedulable`
    unless the reservation is «Confirmada».
    """
    return ReschedulingWindowResponse.from_window(await window_use_case.execute(reservation_id))


@router.post("/{reservation_id}/cotizar-reprogramacion", response_model=StayChangeQuoteResponse)
async def quote_reschedule(
    reservation_id: int,
    body: QuoteReservationRequest,
    quote_use_case: Annotated[QuoteReschedule, Depends(get_quote_reschedule)],
) -> StayChangeQuoteResponse:
    """The comparison of rescheduling to other dates (and rooms); saves nothing.

    Same errors as `reprogramar`: 422 `outside_validity`, 422 `total_below_paid`, 409 `room_not_available`,
    409 `reservation_not_reschedulable`.
    """
    quote = await quote_use_case.execute(
        reservation_id,
        StayRange.validated(body.check_in, body.check_out),
        [room.to_request() for room in body.rooms],
    )
    return StayChangeQuoteResponse.from_quote(quote)


@router.post("/{reservation_id}/reprogramar", response_model=ModifiedReservationResponse)
async def reschedule_reservation(
    reservation_id: int,
    body: QuoteReservationRequest,
    reschedule_use_case: Annotated[RescheduleReservation, Depends(get_reschedule_reservation)],
    publisher: Annotated[RealtimeEventPublisher, Depends(get_realtime_event_publisher)],
    user: Annotated[User, Depends(get_current_user)],
    context: Annotated[RequestContext, Depends(get_request_context)],
) -> ModifiedReservationResponse:
    """Moves a «Confirmada» reservation to other dates inside the validity, keeping the deposit; the guest is emailed (`guest_notified`).

    422 `outside_validity` if the dates (or today) are outside the validity, 422 `total_below_paid`,
    409 `room_not_available`, 409 `reservation_not_reschedulable`.
    """
    rescheduled = await reschedule_use_case.execute(
        RescheduleReservationCommand(
            user_id=user.id,
            reservation_id=reservation_id,
            stay=StayRange.validated(body.check_in, body.check_out),
            rooms=[room.to_request() for room in body.rooms],
            ip_address=context.ip_address,
        )
    )
    await publisher.publish(
        [
            RealtimeEvent.reservation_changed(
                user.hotel_id, reservation_id, rescheduled.change.status
            )
        ]
    )
    return ModifiedReservationResponse.from_modified(rescheduled)


@router.patch("/{reservation_id}", response_model=ModifiedReservationResponse)
async def modify_reservation(
    reservation_id: int,
    body: QuoteReservationRequest,
    modify_use_case: Annotated[ModifyReservation, Depends(get_modify_reservation)],
    publisher: Annotated[RealtimeEventPublisher, Depends(get_realtime_event_publisher)],
    user: Annotated[User, Depends(get_current_user)],
    context: Annotated[RequestContext, Depends(get_request_context)],
) -> ModifiedReservationResponse:
    """Changes dates, rooms and people, keeping the payments; the guest is emailed if they have an email (`guest_notified`)."""
    modified = await modify_use_case.execute(
        ModifyReservationCommand(
            user_id=user.id,
            reservation_id=reservation_id,
            stay=StayRange.validated(body.check_in, body.check_out),
            rooms=[room.to_request() for room in body.rooms],
            ip_address=context.ip_address,
        )
    )
    await publisher.publish(
        [RealtimeEvent.reservation_changed(user.hotel_id, reservation_id, modified.change.status)]
    )
    return ModifiedReservationResponse.from_modified(modified)


@router.post("/{reservation_id}/checkin/cotizar", response_model=CheckInQuoteResponse)
async def quote_check_in(
    reservation_id: int,
    body: QuoteCheckInRequest,
    quote_use_case: Annotated[QuoteCheckIn, Depends(get_quote_check_in)],
) -> CheckInQuoteResponse:
    """The extra person charge, the new total, what is paid and what is left for these people; saves nothing.

    409 `check_in_not_allowed` unless «Confirmada», 409 `check_in_too_early` before the check-in day,
    422 next to `guests` above the maximum capacity of a room.
    """
    return CheckInQuoteResponse.from_quote(
        await quote_use_case.execute(body.to_command(reservation_id))
    )


@router.post("/{reservation_id}/checkin", response_model=CheckedInResponse)
async def check_in_reservation(
    reservation_id: int,
    body: CheckInRequest,
    check_in_use_case: Annotated[CheckInReservation, Depends(get_check_in_reservation)],
    get_reservation_use_case: Annotated[GetReservation, Depends(get_get_reservation)],
    publisher: Annotated[RealtimeEventPublisher, Depends(get_realtime_event_publisher)],
    user: Annotated[User, Depends(get_current_user)],
    context: Annotated[RequestContext, Depends(get_request_context)],
) -> CheckedInResponse:
    """Checks the guest in: identification, people, real arrival (now by default), extra person charge.

    409 `balance_due` unless what is paid covers the total with the extra person charge (pay first, with
    `check_in_guests` in the payment); 409 `room_out_of_service` if a room is «Fuera de servicio»; 409 `check_in_not_allowed`; 409 `check_in_too_early`; 422 on the
    identification, the arrival (`arrived_at`) and the people (`guests`). The rooms become «Ocupada», the
    reservation «En estancia»; the real-time events are queued in the transaction and go out when it commits.
    """
    checked_in = await check_in_use_case.execute(
        body.to_check_in_command(user.hotel_id, user.id, reservation_id, context.ip_address)
    )
    await publisher.publish(checked_in.events)
    reservation = await get_reservation_use_case.execute(reservation_id)
    return CheckedInResponse.from_checked_in(
        checked_in, ReservationDetailResponse.from_view(reservation)
    )


@router.get("/{reservation_id}/cargos", response_model=list[ReservationChargeResponse])
async def list_reservation_charges(
    reservation_id: int,
    list_use_case: Annotated[ListReservationCharges, Depends(get_list_reservation_charges)],
) -> list[ReservationChargeResponse]:
    """The extra charges of the account, the oldest first: description, room, quantity, unit, subtotal, who and when. 404 if the reservation does not exist."""
    return [
        ReservationChargeResponse.from_charge(charge)
        for charge in await list_use_case.execute(reservation_id)
    ]


@router.post(
    "/{reservation_id}/cargos",
    response_model=ReservationChargeResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_reservation_charge(
    reservation_id: int,
    body: AddReservationChargeRequest,
    add_use_case: Annotated[AddReservationCharge, Depends(get_add_reservation_charge)],
    publisher: Annotated[RealtimeEventPublisher, Depends(get_realtime_event_publisher)],
    user: Annotated[User, Depends(get_current_user)],
    context: Annotated[RequestContext, Depends(get_request_context)],
) -> ReservationChargeResponse:
    """Adds an extra charge to a stay: from the catalog (`extra_charge_type_id`, its suggested amount unless `unit_amount` adjusts it) or free (description and amount).

    409 `charge_not_allowed` unless the reservation is «En estancia»; 404 if the catalog charge is unknown;
    422 next to `quantity` (above 0), `unit_amount` (not negative), `description` (required without a
    catalog charge) or `reservation_room_id` (a room of this reservation).
    """
    added = await add_use_case.execute(
        body.to_command(user.hotel_id, user.id, reservation_id, context.ip_address)
    )
    await publisher.publish(added.events)
    return ReservationChargeResponse.from_charge(added.charge)


@router.get("/{reservation_id}/estado-cuenta", response_model=AccountStatementResponse)
async def get_account_statement(
    reservation_id: int,
    statement_use_case: Annotated[GetAccountStatement, Depends(get_get_account_statement)],
) -> AccountStatementResponse:
    """The full account: lodging per night and room, extra charges, payments with their methods and the totals.

    `late_checkout_suggestion` is the catalog charge `late_checkout` when the stay is «En estancia», it is past the
    check-out time of the hotel on the departure day (or the departure day passed), the charge is active and the
    account does not carry it yet. It is only a suggestion: the screen adds it with the charges endpoint. 404 if
    the reservation does not exist.
    """
    return AccountStatementResponse.from_statement(await statement_use_case.execute(reservation_id))


@router.post("/{reservation_id}/checkout", response_model=CheckedOutResponse)
async def check_out_reservation(
    reservation_id: int,
    check_out_use_case: Annotated[CheckOutReservation, Depends(get_check_out_reservation)],
    publisher: Annotated[RealtimeEventPublisher, Depends(get_realtime_event_publisher)],
    user: Annotated[User, Depends(get_current_user)],
    context: Annotated[RequestContext, Depends(get_request_context)],
) -> CheckedOutResponse:
    """Closes the stay: the reservation is «Finalizada», its rooms «Sucia» and housekeeping gets a pending task per room.

    409 `balance_due` unless the balance is $0 (charge it first with the payments endpoint); 409
    `check_out_not_allowed` unless «En estancia». The real-time events are queued in the transaction and go out when it commits.
    """
    checked_out = await check_out_use_case.execute(
        CheckOutCommand(user.hotel_id, user.id, reservation_id, context.ip_address)
    )
    await publisher.publish(checked_out.events)
    return CheckedOutResponse.from_checked_out(checked_out)
