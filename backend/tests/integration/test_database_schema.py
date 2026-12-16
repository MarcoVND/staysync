"""The schema, as seen by the real database roles: tenant isolation, privileges and constraints."""

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from backend.infrastructure.database.tenant_context import PostgresTenantContext
from tests.integration.conftest import APP_DATABASE_URL, CreateHotel
from tests.integration.database_helpers import (
    HotelData,
    create_hotel_data,
    scalar,
    scalars,
    transaction,
)

PERMISSION_DENIED = "permission denied"


@pytest.fixture
async def hotel_a(create_hotel: CreateHotel, session_factory) -> HotelData:
    hotel_id = await create_hotel("Hotel A", "hotel-a")
    async with session_factory() as session, session.begin():
        return await create_hotel_data(await session.connection(), hotel_id, "a")


@pytest.fixture
async def hotel_b(create_hotel: CreateHotel, session_factory, hotel_a: HotelData) -> HotelData:
    hotel_id = await create_hotel("Hotel B", "hotel-b")
    async with session_factory() as session, session.begin():
        return await create_hotel_data(await session.connection(), hotel_id, "b")


# --- Layer 2: row-level security ---


async def test_without_hotel_context_hotel_tables_look_empty(
    app_engine: AsyncEngine, hotel_a: HotelData
):
    async with transaction(app_engine) as connection:
        for table in (
            "users",
            "rooms",
            "guests",
            "reservations",
            "locations",
            "hotel_settings",
            "hotels",
        ):
            assert await scalar(connection, f"SELECT count(*) FROM {table}") == 0, table


async def test_hotel_context_only_shows_its_own_rows(
    app_engine: AsyncEngine, hotel_a: HotelData, hotel_b: HotelData
):
    async with transaction(app_engine, hotel_a.hotel_id) as connection:
        assert await scalars(connection, "SELECT id FROM users") == [hotel_a.user_id]
        assert await scalars(connection, "SELECT id FROM rooms") == [hotel_a.room_id]
        assert await scalars(connection, "SELECT id FROM hotels") == [hotel_a.hotel_id]
        # Nothing filters by hotel_id by hand: asking for the other hotel's row finds nothing.
        assert (
            await scalars(connection, "SELECT id FROM users WHERE id = :id", id=hotel_b.user_id)
            == []
        )


async def test_hotel_context_cannot_update_rows_of_another_hotel(
    app_engine: AsyncEngine, session_factory, hotel_a: HotelData, hotel_b: HotelData
):
    async with transaction(app_engine, hotel_a.hotel_id) as connection:
        result = await connection.execute(text("UPDATE guests SET full_name = 'Hackeado'"))
        assert result.rowcount == 1  # only the guest of hotel A

    async with session_factory() as session:
        names = dict((await session.execute(text("SELECT hotel_id, full_name FROM guests"))).all())
    assert names[hotel_a.hotel_id] == "Hackeado"
    assert names[hotel_b.hotel_id] == "Huésped b"


async def test_hotel_context_cannot_insert_rows_for_another_hotel(
    app_engine: AsyncEngine, hotel_a: HotelData, hotel_b: HotelData
):
    with pytest.raises(DBAPIError, match="row-level security"):
        async with transaction(app_engine, hotel_a.hotel_id) as connection:
            await connection.execute(
                text(
                    "INSERT INTO guests (hotel_id, full_name, phone) "
                    "VALUES (:hotel_id, 'Intruso', '1')"
                ),
                {"hotel_id": hotel_b.hotel_id},
            )


async def test_inserts_take_the_hotel_from_the_context(app_engine: AsyncEngine, hotel_a: HotelData):
    async with transaction(app_engine, hotel_a.hotel_id) as connection:
        hotel_id = await scalar(
            connection,
            "INSERT INTO guests (full_name, phone) VALUES ('Sin hotel', '1') RETURNING hotel_id",
        )
    assert hotel_id == hotel_a.hotel_id


async def test_insert_without_context_fails(app_engine: AsyncEngine, hotel_a: HotelData):
    with pytest.raises(DBAPIError, match="row-level security"):
        async with transaction(app_engine) as connection:
            await connection.execute(
                text("INSERT INTO guests (full_name, phone) VALUES ('x', '1')")
            )


async def test_pooled_connection_does_not_keep_the_previous_hotel(hotel_a: HotelData):
    pooled_engine = create_async_engine(APP_DATABASE_URL, pool_size=1, max_overflow=0)
    try:
        async with transaction(pooled_engine, hotel_a.hotel_id) as connection:
            first_pid = await scalar(connection, "SELECT pg_backend_pid()")
            assert await scalar(connection, "SELECT app_current_hotel_id()") == hotel_a.hotel_id
        async with transaction(pooled_engine) as connection:
            assert (
                await scalar(connection, "SELECT pg_backend_pid()") == first_pid
            )  # same connection
            assert await scalar(connection, "SELECT app_current_hotel_id()") is None
            assert await scalar(connection, "SELECT count(*) FROM users") == 0
    finally:
        await pooled_engine.dispose()


async def test_tenant_context_component_scopes_the_transaction(
    app_session_factory, hotel_a: HotelData, hotel_b: HotelData
):
    async with app_session_factory() as session, session.begin():
        await PostgresTenantContext(session).activate(hotel_b.hotel_id)
        ids = (await session.execute(text("SELECT id FROM users"))).scalars().all()
    assert ids == [hotel_b.user_id]


# --- Layer 1: composite foreign keys ---


async def test_composite_foreign_key_rejects_references_to_another_hotel(
    engine: AsyncEngine, hotel_a: HotelData, hotel_b: HotelData
):
    # The owner bypasses RLS, so only the composite FK stands between the two hotels.
    with pytest.raises(IntegrityError, match="rooms_hotel_id_location_id_fkey"):
        async with transaction(engine) as connection:
            await connection.execute(
                text(
                    "INSERT INTO rooms (hotel_id, location_id, room_type_id, code) "
                    "VALUES (:hotel_id, :location_id, :room_type_id, '999')"
                ),
                {
                    "hotel_id": hotel_a.hotel_id,
                    "location_id": hotel_b.location_id,
                    "room_type_id": hotel_a.room_type_id,
                },
            )


async def test_app_cannot_point_a_reservation_to_a_guest_of_another_hotel(
    app_engine: AsyncEngine, hotel_a: HotelData, hotel_b: HotelData
):
    with pytest.raises(IntegrityError, match="reservations_hotel_id_guest_id_fkey"):
        async with transaction(app_engine, hotel_a.hotel_id) as connection:
            await connection.execute(
                text(
                    "INSERT INTO reservations (folio, guest_id, deposit_percentage, created_by) "
                    "VALUES ('R-9', :guest_id, 50, :user_id)"
                ),
                {"guest_id": hotel_b.guest_id, "user_id": hotel_a.user_id},
            )


async def test_unique_names_are_per_hotel(
    engine: AsyncEngine, hotel_a: HotelData, hotel_b: HotelData
):
    async with transaction(engine) as connection:  # both hotels already have the folio R-0001
        assert (
            await scalar(connection, "SELECT count(*) FROM reservations WHERE folio = 'R-0001'")
            == 2
        )
    with pytest.raises(IntegrityError, match="reservations_hotel_id_folio_key"):
        async with transaction(engine) as connection:
            await connection.execute(
                text(
                    "INSERT INTO reservations (hotel_id, folio, guest_id, deposit_percentage, created_by) "
                    "VALUES (:hotel_id, 'R-0001', :guest_id, 50, :user_id)"
                ),
                {
                    "hotel_id": hotel_a.hotel_id,
                    "guest_id": hotel_a.guest_id,
                    "user_id": hotel_a.user_id,
                },
            )


async def test_email_is_unique_across_hotels_ignoring_case(
    engine: AsyncEngine, hotel_a: HotelData, hotel_b: HotelData
):
    with pytest.raises(IntegrityError, match="users_email_lower_uq"):
        async with transaction(engine) as connection:
            await connection.execute(
                text(
                    "INSERT INTO users (hotel_id, full_name, email, role) "
                    "VALUES (:hotel_id, 'Otra', 'A@HOTEL.MX', 'manager')"
                ),
                {"hotel_id": hotel_b.hotel_id},
            )


# --- Layer 3: roles and privileges ---


@pytest.mark.parametrize(
    "statement",
    [
        "SELECT count(*) FROM platform_users",
        "SELECT count(*) FROM platform_sessions",
        "SELECT count(*) FROM platform_auth_tokens",
        "SELECT count(*) FROM platform_audit_logs",
        "INSERT INTO platform_audit_logs (action, entity_type) VALUES ('x', 'y')",
        "SELECT provision_hotel('Intruso', 'intruso', 'America/Mexico_City')",
        "UPDATE hotels SET status = 'cancelled'",
        "INSERT INTO hotels (name, slug) VALUES ('Intruso', 'intruso')",
        "DELETE FROM users",
        "DELETE FROM guests",
        "UPDATE audit_logs SET action = 'borrado'",
        "DELETE FROM audit_logs",
        "TRUNCATE users",
    ],
)
async def test_app_role_is_denied(app_engine: AsyncEngine, hotel_a: HotelData, statement: str):
    with pytest.raises(DBAPIError, match=PERMISSION_DENIED):
        async with transaction(app_engine, hotel_a.hotel_id) as connection:
            await connection.execute(text(statement))


async def test_app_role_has_no_privilege_at_all_on_platform_tables(
    app_engine: AsyncEngine, hotel_a: HotelData
):
    async with transaction(app_engine) as connection:
        granted = await scalars(
            connection,
            "SELECT t.table_name FROM information_schema.tables t, "
            "unnest(ARRAY['SELECT','INSERT','UPDATE','DELETE','REFERENCES','TRIGGER']) p "
            "WHERE t.table_name LIKE 'platform\\_%' AND has_table_privilege('staysync_app', t.table_name, p)",
        )
    assert granted == []


async def test_app_role_may_append_to_the_audit_log_and_delete_only_allowed_rows(
    app_engine: AsyncEngine, hotel_a: HotelData
):
    async with transaction(app_engine, hotel_a.hotel_id) as connection:
        await connection.execute(
            text(
                "INSERT INTO audit_logs (user_id, action, entity_type, entity_id) "
                "VALUES (:user_id, 'create', 'guest', 1)"
            ),
            {"user_id": hotel_a.user_id},
        )
        await connection.execute(
            text(
                "INSERT INTO push_subscriptions (user_id, endpoint, p256dh_key, auth_key) "
                "VALUES (:user_id, 'https://push.example/1', 'k', 'a')"
            ),
            {"user_id": hotel_a.user_id},
        )
        assert (await connection.execute(text("DELETE FROM push_subscriptions"))).rowcount == 1


async def test_platform_role_provisions_a_hotel_and_reads_it_only_with_context(
    platform_engine: AsyncEngine, hotel_a: HotelData
):
    async with transaction(platform_engine) as connection:
        new_hotel_id = await scalar(
            connection, "SELECT provision_hotel('Hotel Nuevo', 'hotel-nuevo', 'America/Cancun')"
        )
        assert await scalar(connection, "SELECT count(*) FROM hotels") == 2  # sees every hotel
        # ...but the data inside a hotel is empty until the transaction is scoped to one.
        assert await scalar(connection, "SELECT count(*) FROM extra_charge_types") == 0

    async with transaction(platform_engine, new_hotel_id) as connection:
        assert await scalar(connection, "SELECT timezone FROM hotel_settings") == "America/Cancun"
        assert await scalar(connection, "SELECT count(*) FROM extra_charge_types") == 4
        assert (
            await scalar(connection, "SELECT count(*) FROM users") == 0
        )  # hotel A's users stay hidden


async def test_platform_role_manages_hotel_status_and_its_own_team(
    platform_engine: AsyncEngine, hotel_a: HotelData
):
    async with transaction(platform_engine) as connection:
        await connection.execute(
            text("UPDATE hotels SET status = 'suspended' WHERE id = :id"), {"id": hotel_a.hotel_id}
        )
        await connection.execute(
            text(
                "INSERT INTO platform_users (full_name, email, role) "
                "VALUES ('Soporte', 'soporte@staysync.dev', 'support')"
            )
        )
        await connection.execute(
            text(
                "INSERT INTO platform_audit_logs (hotel_id, action, entity_type) VALUES (:id, 'hotel_suspended', 'hotel')"
            ),
            {"id": hotel_a.hotel_id},
        )
        assert await scalar(connection, "SELECT status FROM hotels") == "suspended"


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE reservations SET notes = 'x'",
        "DELETE FROM reservations",
        "INSERT INTO rooms (location_id, room_type_id, code) VALUES (1, 1, 'x')",
        "INSERT INTO payments (reservation_id, cash_shift_id, concept, receipt_number) VALUES (1, 1, 'deposit', 'x')",
        "UPDATE users SET full_name = 'x'",
        "UPDATE audit_logs SET action = 'x'",
        "DELETE FROM platform_audit_logs",
        "UPDATE platform_audit_logs SET action = 'x'",
        "DELETE FROM hotels",
        "UPDATE auth_tokens SET token_hash = 'x'",
    ],
)
async def test_platform_role_cannot_modify_hotel_data(
    platform_engine: AsyncEngine, hotel_a: HotelData, statement: str
):
    with pytest.raises(DBAPIError, match=PERMISSION_DENIED):
        async with transaction(platform_engine, hotel_a.hotel_id) as connection:
            await connection.execute(text(statement))


async def test_platform_role_can_invite_a_manager_in_a_hotel(
    platform_engine: AsyncEngine, hotel_a: HotelData
):
    async with transaction(platform_engine, hotel_a.hotel_id) as connection:
        user_id = await scalar(
            connection,
            "INSERT INTO users (full_name, email, role) VALUES ('Nuevo', 'nuevo@hotel.mx', 'manager') "
            "RETURNING id",
        )
        await connection.execute(
            text(
                "INSERT INTO auth_tokens (user_id, purpose, token_hash, expires_at) "
                "VALUES (:user_id, 'account_setup', 'hash', now() + interval '1 day')"
            ),
            {"user_id": user_id},
        )
        await connection.execute(text("UPDATE auth_tokens SET used_at = now()"))
        await connection.execute(
            text(
                "INSERT INTO email_notifications (type, recipient_email, user_id) "
                "VALUES ('account_setup', 'nuevo@hotel.mx', :user_id)"
            ),
            {"user_id": user_id},
        )
        await connection.execute(
            text(
                "INSERT INTO audit_logs (action, entity_type, entity_id) VALUES ('support_access', 'hotel', 1)"
            )
        )


async def test_app_roles_are_not_privileged_and_own_nothing(
    engine: AsyncEngine, hotel_a: HotelData
):
    async with transaction(engine) as connection:
        flags = (
            await connection.execute(
                text(
                    "SELECT rolname, rolsuper, rolbypassrls, rolcreaterole, rolcreatedb FROM pg_roles "
                    "WHERE rolname IN ('staysync_app', 'staysync_platform') ORDER BY rolname"
                )
            )
        ).all()
        owned = await scalars(
            connection,
            "SELECT c.relname FROM pg_class c JOIN pg_roles r ON r.oid = c.relowner "
            "WHERE r.rolname IN ('staysync_app', 'staysync_platform')",
        )
        owned_functions = await scalars(
            connection,
            "SELECT p.proname FROM pg_proc p JOIN pg_roles r ON r.oid = p.proowner "
            "WHERE r.rolname IN ('staysync_app', 'staysync_platform')",
        )
    assert [tuple(flag) for flag in flags] == [
        ("staysync_app", False, False, False, False),
        ("staysync_platform", False, False, False, False),
    ]
    assert owned == [] and owned_functions == []


# --- Functions ---


async def test_auth_functions_find_the_hotel_without_context(
    app_engine: AsyncEngine, session_factory, hotel_a: HotelData, hotel_b: HotelData
):
    async with session_factory() as session, session.begin():
        session_id = await scalar(
            await session.connection(),
            "INSERT INTO user_sessions (hotel_id, user_id, refresh_token_hash, expires_at) "
            "VALUES (:hotel_id, :user_id, 'session-hash', now() + interval '1 hour') RETURNING id",
            hotel_id=hotel_b.hotel_id,
            user_id=hotel_b.user_id,
        )
        await session.execute(
            text(
                "INSERT INTO auth_tokens (hotel_id, user_id, purpose, token_hash, expires_at) "
                "VALUES (:hotel_id, :user_id, 'password_reset', 'token-hash', now() + interval '1 hour')"
            ),
            {"hotel_id": hotel_b.hotel_id, "user_id": hotel_b.user_id},
        )

    async with transaction(app_engine) as connection:
        user = (
            await connection.execute(text("SELECT * FROM auth_find_user_by_email('B@Hotel.MX')"))
        ).one()
        assert tuple(user) == (hotel_b.user_id, hotel_b.hotel_id, "active")
        assert (
            await connection.execute(
                text("SELECT * FROM auth_find_user_by_email('nadie@hotel.mx')")
            )
        ).first() is None
        found_session = (
            await connection.execute(text("SELECT * FROM auth_find_session('session-hash')"))
        ).one()
        assert tuple(found_session) == (session_id, hotel_b.user_id, hotel_b.hotel_id)
        token = (
            await connection.execute(text("SELECT * FROM auth_find_token('token-hash')"))
        ).one()
        assert (token.user_id, token.hotel_id, token.purpose) == (
            hotel_b.user_id,
            hotel_b.hotel_id,
            "password_reset",
        )
        assert (
            await connection.execute(text("SELECT * FROM auth_find_session('otro')"))
        ).first() is None


async def test_jobs_active_hotels_lists_only_trial_and_active_hotels(
    app_engine: AsyncEngine, session_factory, hotel_a: HotelData, hotel_b: HotelData
):
    async with session_factory() as session, session.begin():
        await session.execute(
            text("UPDATE hotels SET status = 'suspended' WHERE id = :id"), {"id": hotel_b.hotel_id}
        )
    async with transaction(app_engine) as connection:
        rows = (
            await connection.execute(text("SELECT hotel_id, timezone FROM jobs_active_hotels()"))
        ).all()
    assert [tuple(row) for row in rows] == [(hotel_a.hotel_id, "America/Mexico_City")]


async def test_provision_hotel_creates_settings_and_the_four_extra_charges(
    engine: AsyncEngine, hotel_a: HotelData
):
    async with transaction(engine) as connection:
        settings = (
            await connection.execute(
                text(
                    "SELECT deposit_percentage, hold_hours, reschedule_validity_value, "
                    "reschedule_validity_unit, check_in_time, check_out_time, timezone "
                    "FROM hotel_settings WHERE hotel_id = :id"
                ),
                {"id": hotel_a.hotel_id},
            )
        ).one()
        charges = (
            await connection.execute(
                text(
                    "SELECT name, system_code, suggested_amount FROM extra_charge_types ORDER BY id"
                )
            )
        ).all()
        status = await scalar(
            connection, "SELECT status FROM hotels WHERE id = :id", id=hotel_a.hotel_id
        )
    assert tuple(settings)[:4] == (Decimal("50"), 24, 3, "month")
    assert (str(settings.check_in_time), str(settings.check_out_time)) == ("15:00:00", "12:00:00")
    assert [tuple(charge) for charge in charges] == [
        ("Persona adicional", "additional_person", 0),
        ("Salida tardía", "late_checkout", 0),
        ("Mascota", "pet", 0),
        ("Daños", "damages", 0),
    ]
    assert status == "active"


async def test_security_definer_functions_are_only_executable_by_their_roles(
    engine: AsyncEngine, hotel_a: HotelData
):
    app, platform = "staysync_app", "staysync_platform"
    allowed_roles = {
        "auth_find_user_by_email(text)": {
            app,
            platform,
        },  # the panel checks duplicates when inviting a manager
        "auth_find_session(text)": {app},
        "auth_find_token(text)": {app},
        "jobs_active_hotels()": {app},
        "provision_hotel(text, text, text)": {platform},
    }
    async with transaction(engine) as connection:
        for function, expected_roles in allowed_roles.items():
            for role in (app, platform, "public"):
                can_execute = await scalar(
                    connection, f"SELECT has_function_privilege('{role}', '{function}', 'EXECUTE')"
                )
                assert can_execute == (role in expected_roles), (function, role)


# --- Named constraints ---


async def test_reservation_rooms_no_overlap(engine: AsyncEngine, hotel_a: HotelData):
    insert = text(
        "INSERT INTO reservation_rooms (hotel_id, reservation_id, room_id, check_in_date, check_out_date, "
        "guests_count, released_at) VALUES (:hotel_id, :reservation_id, :room_id, :check_in, :check_out, 2, :released_at)"
    )

    def booking(check_in: date, check_out: date, released_at: datetime | None = None) -> dict:
        return {
            "hotel_id": hotel_a.hotel_id,
            "reservation_id": hotel_a.reservation_id,
            "room_id": hotel_a.room_id,
            "check_in": check_in,
            "check_out": check_out,
            "released_at": released_at,
        }

    async with transaction(engine) as connection:
        await connection.execute(insert, booking(date(2026, 7, 1), date(2026, 7, 5)))
        # The day of check-out is free: [check_in, check_out) ranges that only touch do not overlap.
        await connection.execute(insert, booking(date(2026, 7, 5), date(2026, 7, 7)))

    with pytest.raises(IntegrityError, match="reservation_rooms_no_overlap"):
        async with transaction(engine) as connection:
            await connection.execute(insert, booking(date(2026, 7, 3), date(2026, 7, 6)))

    # A released booking stops blocking the room, and a released range never blocks.
    async with transaction(engine) as connection:
        await connection.execute(
            text(
                "UPDATE reservation_rooms SET released_at = now() WHERE check_in_date = '2026-07-01'"
            )
        )
        await connection.execute(insert, booking(date(2026, 7, 1), date(2026, 7, 5)))
        await connection.execute(
            insert, booking(date(2026, 7, 2), date(2026, 7, 4), released_at=datetime.now(UTC))
        )


async def test_cash_shifts_one_open_per_user(engine: AsyncEngine, hotel_a: HotelData):
    insert = text(
        "INSERT INTO cash_shifts (hotel_id, user_id, location_id, opening_float, counted_cash, closed_at) "
        "VALUES (:hotel_id, :user_id, :location_id, 500, :counted_cash, :closed_at)"
    )
    base = {
        "hotel_id": hotel_a.hotel_id,
        "user_id": hotel_a.user_id,
        "location_id": hotel_a.location_id,
    }
    closed = {"counted_cash": 500, "closed_at": datetime.now(UTC)}
    open_shift = {"counted_cash": None, "closed_at": None}

    async with transaction(engine) as connection:
        await connection.execute(insert, base | closed)
        await connection.execute(insert, base | closed)  # any number of closed shifts
        await connection.execute(insert, base | open_shift)
    with pytest.raises(IntegrityError, match="cash_shifts_one_open_per_user"):
        async with transaction(engine) as connection:
            await connection.execute(insert, base | open_shift)
    with pytest.raises(IntegrityError, match="cash_shifts_close_data_complete"):
        async with transaction(engine) as connection:
            await connection.execute(insert, base | {"counted_cash": 10, "closed_at": None})


async def test_cleaning_tasks_one_open_per_room(engine: AsyncEngine, hotel_a: HotelData):
    insert = text(
        "INSERT INTO cleaning_tasks (hotel_id, room_id, status, assigned_to) "
        "VALUES (:hotel_id, :room_id, CAST(:status AS cleaning_task_status), :assigned_to)"
    )
    base = {"hotel_id": hotel_a.hotel_id, "room_id": hotel_a.room_id}

    async with transaction(engine) as connection:
        await connection.execute(insert, base | {"status": "done", "assigned_to": hotel_a.user_id})
        await connection.execute(insert, base | {"status": "cancelled", "assigned_to": None})
        await connection.execute(
            insert, base | {"status": "assigned", "assigned_to": hotel_a.user_id}
        )
    with pytest.raises(IntegrityError, match="cleaning_tasks_one_open_per_room"):
        async with transaction(engine) as connection:
            await connection.execute(insert, base | {"status": "pending", "assigned_to": None})
    with pytest.raises(IntegrityError, match="cleaning_tasks_assignee_required"):
        async with transaction(engine) as connection:
            await connection.execute(insert, base | {"status": "done", "assigned_to": None})


async def _create_payment(
    connection, data: HotelData, concept: str, receipt: str, shift_id: int
) -> int:
    return await scalar(
        connection,
        "INSERT INTO payments (hotel_id, reservation_id, cash_shift_id, concept, receipt_number) "
        "VALUES (:hotel_id, :reservation_id, :shift_id, CAST(:concept AS payment_concept), :receipt) RETURNING id",
        hotel_id=data.hotel_id,
        reservation_id=data.reservation_id,
        shift_id=shift_id,
        concept=concept,
        receipt=receipt,
    )


async def _open_shift(connection, data: HotelData, opening_float: int = 500) -> int:
    return await scalar(
        connection,
        "INSERT INTO cash_shifts (hotel_id, user_id, location_id, opening_float) "
        "VALUES (:hotel_id, :user_id, :location_id, :opening_float) RETURNING id",
        hotel_id=data.hotel_id,
        user_id=data.user_id,
        location_id=data.location_id,
        opening_float=opening_float,
    )


async def test_payment_lines_reference_and_cash_rules(engine: AsyncEngine, hotel_a: HotelData):
    insert = text(
        "INSERT INTO payment_lines (hotel_id, payment_id, method, amount, amount_received, reference) "
        "VALUES (:hotel_id, :payment_id, CAST(:method AS payment_method), :amount, :received, :reference)"
    )
    async with transaction(engine) as connection:
        shift_id = await _open_shift(connection, hotel_a)
        payment_id = await _create_payment(connection, hotel_a, "deposit", "A-1", shift_id)
        base = {
            "hotel_id": hotel_a.hotel_id,
            "payment_id": payment_id,
            "received": None,
            "reference": None,
        }
        await connection.execute(insert, base | {"method": "cash", "amount": 100, "received": 200})
        await connection.execute(
            insert, base | {"method": "transfer", "amount": 100, "reference": "SPEI-1"}
        )
        await connection.execute(
            insert, base | {"method": "card_terminal", "amount": 100, "reference": "AUT-9"}
        )

    invalid = [
        ("payment_lines_reference", base | {"method": "transfer", "amount": 100}),
        ("payment_lines_reference", base | {"method": "card_terminal", "amount": 100}),
        ("payment_lines_amount_positive", base | {"method": "cash", "amount": 0}),
        (
            "payment_lines_amount_received_cash_only",
            base | {"method": "cash", "amount": 100, "received": 50},
        ),
        (
            "payment_lines_amount_received_cash_only",
            base | {"method": "transfer", "amount": 100, "reference": "x", "received": 100},
        ),
    ]
    for constraint, params in invalid:
        with pytest.raises(IntegrityError, match=constraint):
            async with transaction(engine) as connection:
                await connection.execute(insert, params)


async def test_audit_logs_single_actor(engine: AsyncEngine, hotel_a: HotelData):
    async with transaction(engine) as connection:
        platform_user_id = await scalar(
            connection,
            "INSERT INTO platform_users (full_name, email, role) VALUES ('Soporte', 's@staysync.dev', 'support') RETURNING id",
        )
    insert = text(
        "INSERT INTO audit_logs (hotel_id, user_id, platform_user_id, action, entity_type, entity_id) "
        "VALUES (:hotel_id, :user_id, :platform_user_id, 'update', 'user', 1)"
    )
    base = {"hotel_id": hotel_a.hotel_id}
    async with transaction(engine) as connection:
        await connection.execute(
            insert, base | {"user_id": hotel_a.user_id, "platform_user_id": None}
        )
        await connection.execute(
            insert, base | {"user_id": None, "platform_user_id": platform_user_id}
        )
        await connection.execute(
            insert, base | {"user_id": None, "platform_user_id": None}
        )  # the system
    with pytest.raises(IntegrityError, match="audit_logs_single_actor"):
        async with transaction(engine) as connection:
            await connection.execute(
                insert, base | {"user_id": hotel_a.user_id, "platform_user_id": platform_user_id}
            )


@pytest.mark.parametrize(
    ("sql", "constraint"),
    [
        ("INSERT INTO hotels (name, slug) VALUES ('X', 'Mal Slug')", "hotels_slug_format"),
        ("INSERT INTO hotels (name, slug) VALUES ('X', 'doble--guion')", "hotels_slug_format"),
        (
            "INSERT INTO platform_users (full_name, email, role, mfa_enabled) VALUES ('X', 'x@x.mx', 'support', true)",
            "platform_users_mfa_requires_secret",
        ),
        (
            "INSERT INTO platform_users (full_name, email, role) VALUES ('X', 'X@STAYSYNC.dev', 'support'), ('Y', 'x@staysync.dev', 'support')",
            "platform_users_email_lower_uq",
        ),
    ],
)
async def test_platform_constraints(engine: AsyncEngine, sql: str, constraint: str):
    with pytest.raises(IntegrityError, match=constraint):
        async with transaction(engine) as connection:
            await connection.execute(text(sql))


@pytest.mark.parametrize(
    ("sql", "constraint"),
    [
        (
            "INSERT INTO users (hotel_id, full_name, email, role) VALUES (:h, 'L', 'l@hotel.mx', 'housekeeping')",
            "users_housekeeping_requires_location",
        ),
        (
            "INSERT INTO room_types (hotel_id, name, included_capacity, max_capacity, base_price) VALUES (:h, 't', 0, 2, 1)",
            "room_types_included_capacity_min",
        ),
        (
            "INSERT INTO room_types (hotel_id, name, included_capacity, max_capacity, base_price) VALUES (:h, 't', 3, 2, 1)",
            "room_types_max_capacity_min",
        ),
        (
            "INSERT INTO room_types (hotel_id, name, included_capacity, max_capacity, base_price) VALUES (:h, 't', 1, 2, -1)",
            "room_types_base_price_non_negative",
        ),
        (
            "INSERT INTO seasons (hotel_id, name, start_date, end_date) VALUES (:h, 's', '2026-02-02', '2026-02-01')",
            "seasons_valid_date_range",
        ),
        (
            "UPDATE hotel_settings SET deposit_percentage = 101 WHERE hotel_id = :h",
            "hotel_settings_deposit_percentage_range",
        ),
        (
            "UPDATE hotel_settings SET hold_hours = 0 WHERE hotel_id = :h",
            "hotel_settings_hold_hours_positive",
        ),
        (
            "UPDATE hotel_settings SET reschedule_validity_value = 0 WHERE hotel_id = :h",
            "hotel_settings_reschedule_validity_positive",
        ),
        (
            "INSERT INTO extra_charge_types (hotel_id, name, suggested_amount) VALUES (:h, 'n', -1)",
            "extra_charge_types_suggested_amount_non_negative",
        ),
        (
            "UPDATE reservations SET status = 'cancelled' WHERE hotel_id = :h",
            "reservations_cancellation_type_matches_status",
        ),
        (
            "UPDATE reservations SET id_document_type = 'ine' WHERE hotel_id = :h",
            "reservations_id_document_complete",
        ),
        (
            "UPDATE reservations SET actual_check_in_at = now(), actual_check_out_at = now() - interval '1 hour' WHERE hotel_id = :h",
            "reservations_check_out_after_check_in",
        ),
        (
            "INSERT INTO reservation_rooms (hotel_id, reservation_id, room_id, check_in_date, check_out_date, guests_count) "
            "SELECT :h, r.id, rm.id, '2026-01-02', '2026-01-02', 1 FROM reservations r, rooms rm WHERE r.hotel_id = :h AND rm.hotel_id = :h",
            "reservation_rooms_check_out_after_check_in",
        ),
        (
            "INSERT INTO reservation_charges (hotel_id, reservation_id, quantity, unit_amount, created_by) "
            "SELECT :h, r.id, 1, 10, r.created_by FROM reservations r WHERE r.hotel_id = :h",
            "reservation_charges_free_charge_requires_description",
        ),
        (
            "INSERT INTO maintenance_reports (hotel_id, room_id, reported_by, description, status) "
            "SELECT :h, rm.id, u.id, 'falla', 'closed' FROM rooms rm, users u WHERE rm.hotel_id = :h AND u.hotel_id = :h",
            "maintenance_reports_closed_at_matches_status",
        ),
        (
            "INSERT INTO email_notifications (hotel_id, type, recipient_email, status) VALUES (:h, 'payment_receipt', 'a@b.mx', 'sent')",
            "email_notifications_sent_requires_sent_at",
        ),
    ],
)
async def test_check_constraints_of_hotel_tables(
    engine: AsyncEngine, hotel_a: HotelData, sql: str, constraint: str
):
    with pytest.raises(IntegrityError, match=constraint):
        async with transaction(engine) as connection:
            await connection.execute(text(sql), {"h": hotel_a.hotel_id})


# --- Views ---


async def test_account_and_cash_shift_views_compute_the_documented_formulas(
    engine: AsyncEngine, app_engine: AsyncEngine, hotel_a: HotelData, hotel_b: HotelData
):
    async with transaction(engine) as connection:
        h = hotel_a.hotel_id
        active_room = await scalar(
            connection,
            "INSERT INTO reservation_rooms (hotel_id, reservation_id, room_id, check_in_date, check_out_date, guests_count) "
            "VALUES (:h, :r, :room, '2026-08-01', '2026-08-03', 3) RETURNING id",
            h=h,
            r=hotel_a.reservation_id,
            room=hotel_a.room_id,
        )
        second_room = await scalar(
            connection,
            "INSERT INTO rooms (hotel_id, location_id, room_type_id, code) VALUES (:h, :l, :t, '102') RETURNING id",
            h=h,
            l=hotel_a.location_id,
            t=hotel_a.room_type_id,
        )
        released_room = await scalar(
            connection,
            "INSERT INTO reservation_rooms (hotel_id, reservation_id, room_id, check_in_date, check_out_date, guests_count, released_at) "
            "VALUES (:h, :r, :room, '2026-08-01', '2026-08-10', 2, now()) RETURNING id",
            h=h,
            r=hotel_a.reservation_id,
            room=second_room,
        )
        # Lodging: (1000 + 1 extra person x 200) + 1000 = 2200. The released room does not count.
        await connection.execute(
            text(
                "INSERT INTO reservation_room_nights (hotel_id, reservation_room_id, night_date, room_rate, extra_persons, extra_person_rate) VALUES "
                "(:h, :a, '2026-08-01', 1000, 1, 200), (:h, :a, '2026-08-02', 1000, 0, 200), "
                "(:h, :b, '2026-08-01', 500, 0, 0)"
            ),
            {"h": h, "a": active_room, "b": released_room},
        )
        # Charges: 2 x 150 = 300.
        await connection.execute(
            text(
                "INSERT INTO reservation_charges (hotel_id, reservation_id, description, quantity, unit_amount, created_by) "
                "VALUES (:h, :r, 'Mascota', 2, 150, :u)"
            ),
            {"h": h, "r": hotel_a.reservation_id, "u": hotel_a.user_id},
        )
        shift_id = await _open_shift(connection, hotel_a, opening_float=500)
        deposit = await _create_payment(connection, hotel_a, "deposit", "A-1", shift_id)
        settlement = await _create_payment(connection, hotel_a, "settlement", "A-2", shift_id)
        await connection.execute(
            text(
                "INSERT INTO payment_lines (hotel_id, payment_id, method, amount, amount_received, reference) VALUES "
                "(:h, :d, 'cash', 1000, 1000, NULL), (:h, :d, 'transfer', 200, NULL, 'SPEI-1'), "
                "(:h, :s, 'card_terminal', 100, NULL, 'AUT-1'), (:h, :s, 'cash', 300, 500, NULL)"
            ),
            {"h": h, "d": deposit, "s": settlement},
        )
        await connection.execute(
            text("UPDATE cash_shifts SET counted_cash = 1750, closed_at = now() WHERE id = :id"),
            {"id": shift_id},
        )

    # Read through the app role: the views run with the privileges (and RLS) of the invoker.
    async with transaction(app_engine, hotel_a.hotel_id) as connection:
        account = (
            (await connection.execute(text("SELECT * FROM v_reservation_account"))).mappings().one()
        )
        summary = (
            (await connection.execute(text("SELECT * FROM v_cash_shift_summary"))).mappings().one()
        )
    assert account["reservation_id"] == hotel_a.reservation_id
    assert (account["folio"], account["status"]) == ("R-0001", "pending_deposit")
    assert (account["check_in_date"], account["check_out_date"]) == (
        date(2026, 8, 1),
        date(2026, 8, 10),
    )
    assert account["lodging_total"] == Decimal("2200")
    assert account["deposit_required"] == Decimal("1100.00")  # 2200 x 50 / 100
    assert account["charges_total"] == Decimal("300")
    assert account["deposit_paid"] == Decimal("1200")
    assert account["paid_total"] == Decimal("1600")
    assert account["balance_due"] == Decimal("900")  # 2200 + 300 - 1600

    assert (summary["cash_total"], summary["transfer_total"], summary["terminal_total"]) == (
        Decimal("1300"),
        Decimal("200"),
        Decimal("100"),
    )
    assert summary["opening_float"] == Decimal("500")
    assert summary["expected_cash"] == Decimal("1800")  # 500 + 1300
    assert summary["cash_difference"] == Decimal("-50")  # 1750 counted - 1800 expected
    assert summary["location_id"] == hotel_a.location_id

    async with transaction(app_engine, hotel_b.hotel_id) as connection:
        assert await scalar(connection, "SELECT count(*) FROM v_cash_shift_summary") == 0
        accounts = await scalars(connection, "SELECT lodging_total FROM v_reservation_account")
    assert accounts == [Decimal("0")]  # hotel B only sees its own reservation, without lodging


async def test_views_without_lines_are_zero_and_without_context_empty(
    app_engine: AsyncEngine, hotel_a: HotelData
):
    async with transaction(app_engine, hotel_a.hotel_id) as connection:
        account = (
            (await connection.execute(text("SELECT * FROM v_reservation_account"))).mappings().one()
        )
    assert (
        account["lodging_total"]
        == account["charges_total"]
        == account["balance_due"]
        == Decimal("0")
    )
    assert account["check_in_date"] is None
    async with transaction(app_engine) as connection:
        assert await scalar(connection, "SELECT count(*) FROM v_reservation_account") == 0


# --- Catalog: everything the document describes exists ---


async def test_catalog_matches_the_data_dictionary(engine: AsyncEngine, hotel_a: HotelData):
    async with transaction(engine) as connection:
        tables = await scalars(
            connection,
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public' "
            "AND table_type = 'BASE TABLE' AND table_name <> 'alembic_version'",
        )
        views = await scalars(
            connection,
            "SELECT table_name FROM information_schema.views WHERE table_schema = 'public'",
        )
        enums = await scalars(
            connection,
            "SELECT t.typname FROM pg_type t JOIN pg_namespace n ON n.oid = t.typnamespace "
            "WHERE n.nspname = 'public' AND t.typtype = 'e'",
        )
        functions = await scalars(
            connection,
            "SELECT p.proname FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace "
            "WHERE n.nspname = 'public' AND p.prokind = 'f' "
            "AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.objid = p.oid AND d.deptype = 'e')",  # not from btree_gist
        )
        rls_tables = await scalars(
            connection,
            "SELECT relname FROM pg_class WHERE relrowsecurity AND relnamespace = 'public'::regnamespace",
        )
        isolated_tables = await scalars(
            connection, "SELECT tablename FROM pg_policies WHERE policyname = 'tenant_isolation'"
        )
        invoker_views = await scalars(
            connection,
            "SELECT relname FROM pg_class WHERE relkind = 'v' AND relnamespace = 'public'::regnamespace "
            "AND 'security_invoker=true' = ANY (reloptions)",
        )
        scoped_tables = await scalars(
            connection,
            "SELECT table_name FROM information_schema.columns WHERE table_schema = 'public' "
            "AND column_name = 'hotel_id' AND is_nullable = 'NO' "
            "AND column_default = 'app_current_hotel_id()'",
        )
    assert len(tables) == 31
    assert sorted(views) == ["v_cash_shift_summary", "v_reservation_account"]
    assert len(enums) == 19
    assert sorted(functions) == [
        "app_current_hotel_id", "auth_find_session", "auth_find_token", "auth_find_user_by_email",
        "jobs_active_hotels", "provision_hotel",
    ]  # fmt: skip
    platform_tables = {t for t in tables if t.startswith("platform_")}
    assert len(platform_tables) == 4
    # `login_attempts` has neither `hotel_id` nor RLS: the hotel of an email is unknown at login.
    assert sorted(isolated_tables) == sorted(
        set(tables) - platform_tables - {"hotels", "login_attempts"}
    )
    assert len(isolated_tables) == 25
    assert sorted(rls_tables) == sorted([*isolated_tables, "hotels"])
    assert sorted(invoker_views) == sorted(views)
    assert sorted(scoped_tables) == sorted(isolated_tables)


async def test_login_attempts_is_a_global_table_the_two_app_roles_can_write(
    app_engine: AsyncEngine, platform_engine: AsyncEngine, engine: AsyncEngine
):
    async with transaction(engine) as connection:
        columns = await scalars(
            connection,
            "SELECT column_name FROM information_schema.columns WHERE table_name = 'login_attempts'",
        )
        rls = await scalar(
            connection, "SELECT relrowsecurity FROM pg_class WHERE relname = 'login_attempts'"
        )
        index = await scalar(
            connection,
            "SELECT indexdef FROM pg_indexes WHERE indexname = 'ix_login_attempts_key'",
        )
    assert sorted(columns) == ["attempted_at", "email", "id", "ip_address", "scope"]
    assert rls is False
    assert "lower((email)::text)" in index and "attempted_at" in index

    for role_engine, scope in ((app_engine, "hotel"), (platform_engine, "platform")):
        async with transaction(role_engine) as connection:
            await connection.execute(
                text(
                    "INSERT INTO login_attempts (scope, email, ip_address) "
                    "VALUES (CAST(:scope AS login_scope), 'a@b.mx', '10.0.0.1')"
                ),
                {"scope": scope},
            )
            assert await scalar(connection, "SELECT count(*) FROM login_attempts") >= 1
            deleted = await connection.execute(
                text("DELETE FROM login_attempts WHERE email = 'a@b.mx'")
            )
            assert deleted.rowcount >= 1
        # Nothing else: the attempts are append and delete only.
        async with transaction(role_engine) as connection:
            with pytest.raises(DBAPIError, match="permission denied"):
                await connection.execute(text("UPDATE login_attempts SET email = 'x'"))
