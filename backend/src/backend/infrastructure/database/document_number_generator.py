from sqlalchemy import BigInteger, cast, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute

from backend.domain.numbering import DocumentType
from backend.domain.ports import DocumentNumberGenerator
from backend.infrastructure.database.models import PaymentModel, ReservationModel

MAX_LOCK_HOTEL_KEY = 2**31 - 1


class SqlAlchemyDocumentNumberGenerator(DocumentNumberGenerator):
    """Numbers each hotel's documents (the hotel set in the tenant context) under a transaction advisory lock.

    The lock is `pg_advisory_xact_lock(document type, hotel)`: it is held until the caller's
    transaction commits or rolls back, so two concurrent requests of the same hotel and type are
    serialized and the second one sees the first one's committed row. The highest number is
    computed numerically (`R-1000000` > `R-999999`), never by sorting the text.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def next_reservation_folio(self, hotel_id: int) -> str:
        return await self._next(DocumentType.RESERVATION_FOLIO, hotel_id, ReservationModel.folio)

    async def next_receipt_number(self, hotel_id: int) -> str:
        return await self._next(DocumentType.PAYMENT_RECEIPT, hotel_id, PaymentModel.receipt_number)

    async def _next(
        self, document_type: DocumentType, hotel_id: int, column: InstrumentedAttribute[str]
    ) -> str:
        await self._lock(document_type, hotel_id)
        digits = func.substring(column, document_type.number_pattern)
        highest = await self._session.scalar(
            select(func.max(cast(digits, BigInteger))).where(digits.is_not(None))
        )
        return document_type.next_after(highest)

    async def _lock(self, document_type: DocumentType, hotel_id: int) -> None:
        # Two int4 keys: the type and the hotel. A hotel id above int4 is folded; sharing a lock
        # with another hotel only makes the two wait for each other, never mixes their numbers.
        await self._session.execute(
            text("SELECT pg_advisory_xact_lock(:document_key, :hotel_key)"),
            {
                "document_key": document_type.lock_key,
                "hotel_key": hotel_id % MAX_LOCK_HOTEL_KEY,
            },
        )
