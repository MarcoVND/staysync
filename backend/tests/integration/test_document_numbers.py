import asyncio
from collections.abc import Awaitable, Callable

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.infrastructure.database.document_number_generator import (
    SqlAlchemyDocumentNumberGenerator,
)
from backend.infrastructure.database.tenant_context import PostgresTenantContext
from tests.integration.conftest import CreateHotel, CreateLocation, CreateUser

CONCURRENT_REQUESTS = 50


async def _insert_reservation(
    session: AsyncSession, hotel_id: int, folio: str, guest_id: int, user_id: int
) -> int:
    return (
        await session.execute(
            text(
                "INSERT INTO reservations (hotel_id, folio, guest_id, deposit_percentage, created_by) "
                "VALUES (:hotel_id, :folio, :guest_id, 50, :user_id) RETURNING id"
            ),
            {"hotel_id": hotel_id, "folio": folio, "guest_id": guest_id, "user_id": user_id},
        )
    ).scalar_one()


@pytest.fixture
def create_guest(
    session_factory: async_sessionmaker[AsyncSession],
) -> Callable[[int], Awaitable[int]]:
    async def _create_guest(hotel: int) -> int:
        async with session_factory() as session, session.begin():
            return (
                await session.execute(
                    text(
                        "INSERT INTO guests (hotel_id, full_name, phone) "
                        "VALUES (:hotel_id, 'Huésped', '5551234567') RETURNING id"
                    ),
                    {"hotel_id": hotel},
                )
            ).scalar_one()

    return _create_guest


async def _scoped_generator(session: AsyncSession, hotel: int) -> SqlAlchemyDocumentNumberGenerator:
    await PostgresTenantContext(session).activate(hotel)
    return SqlAlchemyDocumentNumberGenerator(session)


async def _issue_folio(
    factory: async_sessionmaker[AsyncSession], hotel: int, guest_id: int, user_id: int
) -> str:
    async with factory() as session, session.begin():
        generator = await _scoped_generator(session, hotel)
        folio = await generator.next_reservation_folio(hotel)
        await _insert_reservation(session, hotel, folio, guest_id, user_id)
        return folio


async def test_first_numbers_of_a_hotel_start_at_one(
    app_session_factory: async_sessionmaker[AsyncSession], hotel_id: int
) -> None:
    async with app_session_factory() as session, session.begin():
        generator = await _scoped_generator(session, hotel_id)
        assert await generator.next_reservation_folio(hotel_id) == "R-000001"
        assert await generator.next_receipt_number(hotel_id) == "C-000001"


async def test_each_hotel_has_its_own_sequence(
    app_session_factory: async_sessionmaker[AsyncSession],
    create_hotel: CreateHotel,
    create_user: CreateUser,
    create_guest: Callable[[int], Awaitable[int]],
) -> None:
    hotel_a = await create_hotel("Hotel A", "hotel-a")
    hotel_b = await create_hotel("Hotel B", "hotel-b")
    users = {
        hotel: await create_user(email=f"gerente{hotel}@hotel.mx", hotel=hotel)
        for hotel in (hotel_a, hotel_b)
    }
    guests = {hotel: await create_guest(hotel) for hotel in (hotel_a, hotel_b)}

    folios_a = [
        await _issue_folio(app_session_factory, hotel_a, guests[hotel_a], users[hotel_a])
        for _ in range(3)
    ]
    folio_b = await _issue_folio(app_session_factory, hotel_b, guests[hotel_b], users[hotel_b])

    assert folios_a == ["R-000001", "R-000002", "R-000003"]
    assert folio_b == "R-000001"


async def test_continues_from_the_numeric_maximum_not_the_text_maximum(
    app_session_factory: async_sessionmaker[AsyncSession],
    session_factory: async_sessionmaker[AsyncSession],
    hotel_id: int,
    create_user: CreateUser,
    create_guest: Callable[[int], Awaitable[int]],
) -> None:
    user_id = await create_user()
    guest_id = await create_guest(hotel_id)
    async with session_factory() as session, session.begin():
        # As text "R-999999" sorts after "R-1000000", but numerically it is the lower one.
        for folio in ("R-999999", "R-1000000", "R-LEGACY", "R-000005"):
            await session.execute(
                text(
                    "INSERT INTO reservations (hotel_id, folio, guest_id, deposit_percentage, "
                    "created_by) VALUES (:hotel_id, :folio, :guest_id, 50, :user_id)"
                ),
                {"hotel_id": hotel_id, "folio": folio, "guest_id": guest_id, "user_id": user_id},
            )

    async with app_session_factory() as session, session.begin():
        generator = await _scoped_generator(session, hotel_id)
        assert await generator.next_reservation_folio(hotel_id) == "R-1000001"
        assert await generator.next_receipt_number(hotel_id) == "C-000001"


async def test_concurrent_reservations_get_unique_numbers_without_gaps(
    app_session_factory: async_sessionmaker[AsyncSession],
    hotel_id: int,
    create_user: CreateUser,
    create_guest: Callable[[int], Awaitable[int]],
) -> None:
    user_id = await create_user()
    guest_id = await create_guest(hotel_id)

    folios = await asyncio.gather(
        *(
            _issue_folio(app_session_factory, hotel_id, guest_id, user_id)
            for _ in range(CONCURRENT_REQUESTS)
        )
    )

    assert sorted(folios) == [f"R-{number:06d}" for number in range(1, CONCURRENT_REQUESTS + 1)]


async def test_concurrent_receipts_get_unique_numbers_without_gaps(
    app_session_factory: async_sessionmaker[AsyncSession],
    session_factory: async_sessionmaker[AsyncSession],
    hotel_id: int,
    create_user: CreateUser,
    create_location: CreateLocation,
    create_guest: Callable[[int], Awaitable[int]],
) -> None:
    user_id = await create_user()
    location_id = await create_location()
    guest_id = await create_guest(hotel_id)
    async with session_factory() as session, session.begin():
        reservation_id = await _insert_reservation(session, hotel_id, "R-000001", guest_id, user_id)
        cash_shift_id = (
            await session.execute(
                text(
                    "INSERT INTO cash_shifts (hotel_id, user_id, location_id, opening_float) "
                    "VALUES (:hotel_id, :user_id, :location_id, 500) RETURNING id"
                ),
                {"hotel_id": hotel_id, "user_id": user_id, "location_id": location_id},
            )
        ).scalar_one()

    async def issue_receipt() -> str:
        async with app_session_factory() as session, session.begin():
            generator = await _scoped_generator(session, hotel_id)
            receipt = await generator.next_receipt_number(hotel_id)
            await session.execute(
                text(
                    "INSERT INTO payments (reservation_id, cash_shift_id, concept, receipt_number) "
                    "VALUES (:reservation_id, :cash_shift_id, 'deposit', :receipt)"
                ),
                {
                    "reservation_id": reservation_id,
                    "cash_shift_id": cash_shift_id,
                    "receipt": receipt,
                },
            )
            return receipt

    receipts = await asyncio.gather(*(issue_receipt() for _ in range(CONCURRENT_REQUESTS)))

    assert sorted(receipts) == [f"C-{number:06d}" for number in range(1, CONCURRENT_REQUESTS + 1)]
