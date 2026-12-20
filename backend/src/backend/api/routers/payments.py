from typing import Annotated

from fastapi import APIRouter, Depends, status

from backend.api.access_control import require_module
from backend.api.dependencies import (
    RequestContext,
    get_current_user,
    get_get_receipt,
    get_mark_receipt_printed,
    get_realtime_event_publisher,
    get_register_payment,
    get_request_context,
    get_send_receipt_by_email,
)
from backend.api.schemas.payments import (
    ReceiptResponse,
    ReceiptSentResponse,
    RegisteredPaymentResponse,
    RegisterPaymentRequest,
)
from backend.application.payments import (
    GetReceipt,
    MarkReceiptPrinted,
    MarkReceiptPrintedCommand,
    RegisterPayment,
    SendReceiptByEmail,
    SendReceiptByEmailCommand,
)
from backend.domain.access import Module
from backend.domain.enums import ReservationStatus
from backend.domain.ports import RealtimeEventPublisher
from backend.domain.realtime import RealtimeEvent
from backend.domain.users import User

# Payments and receipts are the cash register's work: manager and receptionist (`Module.CASH_REGISTER`).
router = APIRouter(tags=["payments"], dependencies=[Depends(require_module(Module.CASH_REGISTER))])


@router.post(
    "/reservaciones/{reservation_id}/pagos",
    response_model=RegisteredPaymentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def register_payment(
    reservation_id: int,
    body: RegisterPaymentRequest,
    register_payment_use_case: Annotated[RegisterPayment, Depends(get_register_payment)],
    publisher: Annotated[RealtimeEventPublisher, Depends(get_realtime_event_publisher)],
    user: Annotated[User, Depends(get_current_user)],
    context: Annotated[RequestContext, Depends(get_request_context)],
) -> RegisteredPaymentResponse:
    """Charges the reservation and returns the receipt. 409 `no_open_shift` without an open shift; 422 on the lines or over the balance."""
    registered = await register_payment_use_case.execute(
        body.to_command(user.hotel_id, user.id, reservation_id, context.ip_address)
    )
    # A payment moves the balance (and confirms a pending reservation): the open screens refetch.
    await publisher.publish(
        [
            RealtimeEvent.reservation_changed(
                user.hotel_id,
                reservation_id,
                ReservationStatus.CONFIRMED if registered.reservation_confirmed else None,
            )
        ]
    )
    return RegisteredPaymentResponse.from_registered(registered)


@router.get("/comprobantes/{payment_id}", response_model=ReceiptResponse)
async def get_receipt(
    payment_id: int, get_receipt_use_case: Annotated[GetReceipt, Depends(get_get_receipt)]
) -> ReceiptResponse:
    return ReceiptResponse.from_receipt(await get_receipt_use_case.execute(payment_id))


@router.post("/comprobantes/{payment_id}/enviar", response_model=ReceiptSentResponse)
async def send_receipt(
    payment_id: int,
    send_use_case: Annotated[SendReceiptByEmail, Depends(get_send_receipt_by_email)],
    user: Annotated[User, Depends(get_current_user)],
    context: Annotated[RequestContext, Depends(get_request_context)],
) -> ReceiptSentResponse:
    """Queues the receipt email to the guest; 422 next to `email` if the guest has none."""
    recipient = await send_use_case.execute(
        SendReceiptByEmailCommand(payment_id, user.id, context.ip_address)
    )
    return ReceiptSentResponse(recipient_email=recipient)


@router.post("/comprobantes/{payment_id}/impreso", response_model=ReceiptResponse)
async def mark_receipt_printed(
    payment_id: int,
    mark_use_case: Annotated[MarkReceiptPrinted, Depends(get_mark_receipt_printed)],
    user: Annotated[User, Depends(get_current_user)],
    context: Annotated[RequestContext, Depends(get_request_context)],
) -> ReceiptResponse:
    """Saves `printed_at` and returns the receipt."""
    receipt = await mark_use_case.execute(
        MarkReceiptPrintedCommand(payment_id, user.id, context.ip_address)
    )
    return ReceiptResponse.from_receipt(receipt)
