"""Helpers for the database tests: transactions as a given role and small data builders."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine


@asynccontextmanager
async def transaction(
    engine: AsyncEngine, hotel_id: int | None = None
) -> AsyncIterator[AsyncConnection]:
    """One transaction as the role of `engine`, optionally scoped to a hotel like the API does."""
    async with engine.connect() as connection, connection.begin():
        if hotel_id is not None:
            await connection.execute(
                text("SELECT set_config('app.hotel_id', :hotel_id, true)"),
                {"hotel_id": str(hotel_id)},
            )
        yield connection


async def scalar(connection: AsyncConnection, sql: str, **params: Any) -> Any:
    return (await connection.execute(text(sql), params)).scalar_one()


async def scalars(connection: AsyncConnection, sql: str, **params: Any) -> list[Any]:
    return list((await connection.execute(text(sql), params)).scalars())


@dataclass(frozen=True)
class HotelData:
    """Minimal set of related rows of one hotel."""

    hotel_id: int
    location_id: int
    room_type_id: int
    room_id: int
    guest_id: int
    user_id: int
    reservation_id: int


async def create_hotel_data(
    connection: AsyncConnection, hotel_id: int, label: str
) -> HotelData:
    """Insert (as the owner, with explicit hotel_id) a location, room, guest, manager and reservation."""
    params = {"hotel_id": hotel_id, "label": label}
    location_id = await scalar(
        connection,
        "INSERT INTO locations (hotel_id, name, address) "
        "VALUES (:hotel_id, 'Centro ' || :label, 'Calle 1') RETURNING id",
        **params,
    )
    room_type_id = await scalar(
        connection,
        "INSERT INTO room_types (hotel_id, name, included_capacity, max_capacity, base_price) "
        "VALUES (:hotel_id, 'Doble ' || :label, 2, 4, 1000) RETURNING id",
        **params,
    )
    room_id = await scalar(
        connection,
        "INSERT INTO rooms (hotel_id, location_id, room_type_id, code) "
        "VALUES (:hotel_id, :location_id, :room_type_id, '101') RETURNING id",
        location_id=location_id,
        room_type_id=room_type_id,
        **params,
    )
    guest_id = await scalar(
        connection,
        "INSERT INTO guests (hotel_id, full_name, phone) "
        "VALUES (:hotel_id, 'Huésped ' || :label, '5551234567') RETURNING id",
        **params,
    )
    user_id = await scalar(
        connection,
        "INSERT INTO users (hotel_id, full_name, email, role) "
        "VALUES (:hotel_id, 'Gerente ' || :label, :label || '@hotel.mx', 'manager') RETURNING id",
        **params,
    )
    reservation_id = await scalar(
        connection,
        "INSERT INTO reservations (hotel_id, folio, guest_id, deposit_percentage, created_by) "
        "VALUES (:hotel_id, 'R-0001', :guest_id, 50, :user_id) RETURNING id",
        guest_id=guest_id,
        user_id=user_id,
        **params,
    )
    return HotelData(
        hotel_id, location_id, room_type_id, room_id, guest_id, user_id, reservation_id
    )
