from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.enums import ReservationStatus
from backend.domain.payments import NewPayment, PaymentLine, Receipt, ReservationAccount
from backend.domain.ports import PaymentRepository
from backend.infrastructure.database.models import (
    CashShiftModel,
    GuestModel,
    HotelModel,
    LocationModel,
    PaymentLineModel,
    PaymentModel,
    ReservationModel,
    UserModel,
)

_ACCOUNT_QUERY = text(
    "SELECT folio, status, check_in_date, check_out_date, deposit_required, paid_total, balance_due "
    "FROM v_reservation_account WHERE reservation_id = :reservation_id"
)
_BILLED_QUERY = text(
    "SELECT lodging_total + charges_total FROM v_reservation_account "
    "WHERE reservation_id = :reservation_id"
)


class SqlAlchemyPaymentRepository(PaymentRepository):
    """Payments of the hotel in the transaction of the request: row-level security scopes every query."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def lock_reservation_account(self, reservation_id: int) -> ReservationAccount | None:
        guest_id = await self._session.scalar(
            select(ReservationModel.guest_id)
            .where(ReservationModel.id == reservation_id)
            .with_for_update()
        )
        if guest_id is None:
            return None
        # A new statement after the lock: it sees what a concurrent payment just committed.
        row = (
            await self._session.execute(_ACCOUNT_QUERY, {"reservation_id": reservation_id})
        ).one()
        return ReservationAccount(
            reservation_id=reservation_id,
            folio=row.folio,
            status=ReservationStatus(row.status),
            guest_id=guest_id,
            check_in_date=row.check_in_date,
            check_out_date=row.check_out_date,
            deposit_required=row.deposit_required,
            paid_total=row.paid_total,
            balance_due=row.balance_due,
        )

    async def add(self, new_payment: NewPayment) -> int:
        payment = PaymentModel(
            reservation_id=new_payment.reservation_id,
            cash_shift_id=new_payment.cash_shift_id,
            concept=new_payment.concept,
            receipt_number=new_payment.receipt_number,
            created_at=new_payment.created_at,
        )
        self._session.add(payment)
        await self._session.flush()
        self._session.add_all(
            PaymentLineModel(
                payment_id=payment.id,
                method=line.method,
                amount=line.amount,
                amount_received=line.amount_received,
                reference=line.reference,
            )
            for line in new_payment.lines
        )
        await self._session.flush()
        return payment.id

    async def get_receipt(self, payment_id: int) -> Receipt | None:
        row = (
            await self._session.execute(
                select(
                    PaymentModel,
                    HotelModel.name.label("hotel_name"),
                    LocationModel.name.label("location_name"),
                    UserModel.full_name.label("cashier_name"),
                    ReservationModel.folio,
                    GuestModel.full_name.label("guest_name"),
                    GuestModel.email.label("guest_email"),
                )
                .join(HotelModel, HotelModel.id == PaymentModel.hotel_id)
                .join(CashShiftModel, CashShiftModel.id == PaymentModel.cash_shift_id)
                .join(LocationModel, LocationModel.id == CashShiftModel.location_id)
                .join(UserModel, UserModel.id == CashShiftModel.user_id)
                .join(ReservationModel, ReservationModel.id == PaymentModel.reservation_id)
                .join(GuestModel, GuestModel.id == ReservationModel.guest_id)
                .where(PaymentModel.id == payment_id)
            )
        ).one_or_none()
        if row is None:
            return None
        payment = row.PaymentModel
        line_models = await self._session.scalars(
            select(PaymentLineModel)
            .where(PaymentLineModel.payment_id == payment_id)
            .order_by(PaymentLineModel.id)
        )
        return Receipt(
            payment_id=payment.id,
            reservation_id=payment.reservation_id,
            receipt_number=payment.receipt_number,
            hotel_name=row.hotel_name,
            location_name=row.location_name,
            issued_at=payment.created_at,
            printed_at=payment.printed_at,
            folio=row.folio,
            guest_name=row.guest_name,
            guest_email=row.guest_email,
            concept=payment.concept,
            cashier_name=row.cashier_name,
            lines=[
                PaymentLine(line.method, line.amount, line.amount_received, line.reference)
                for line in line_models
            ],
            remaining_balance=await self._balance_after(payment.reservation_id, payment.id),
        )

    async def _balance_after(self, reservation_id: int, payment_id: int) -> Decimal:
        """What the reservation still owed right after the payment: billed minus paid up to it."""
        billed: Decimal = (
            await self._session.execute(_BILLED_QUERY, {"reservation_id": reservation_id})
        ).scalar_one()
        paid = await self._session.scalar(
            select(func.coalesce(func.sum(PaymentLineModel.amount), 0))
            .join(PaymentModel, PaymentModel.id == PaymentLineModel.payment_id)
            .where(PaymentModel.reservation_id == reservation_id, PaymentModel.id <= payment_id)
        )
        return Decimal(billed) - Decimal(paid or 0)

    async def mark_printed(self, payment_id: int, printed_at: datetime) -> None:
        await self._session.execute(
            update(PaymentModel).where(PaymentModel.id == payment_id).values(printed_at=printed_at)
        )
