import asyncio
import json

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from typer.testing import CliRunner

from backend.cli.create_hotel import app as create_hotel_app
from backend.domain.audit import AuditActor, AuditEntry
from backend.infrastructure.database.audit import SqlAlchemyAuditLog, SqlAlchemyPlatformAuditLog
from backend.infrastructure.database.tenant_context import PostgresTenantContext
from tests.integration.conftest import PASSWORD, TEST_HOTEL_SLUG, CreateHotel, CreateUser
from tests.integration.tenancy import TwoHotels
from tests.integration.test_cli import run_create_manager

runner = CliRunner()


def user_entry(actor: AuditActor, entity_id: int = 1) -> AuditEntry:
    return AuditEntry.of_change(
        actor=actor,
        action="create",
        entity_type="user",
        entity_id=entity_id,
        new_values={"full_name": "Ana", "password_hash": "never"},
        ip_address="203.0.113.7",
    )


async def audit_rows(session_factory: async_sessionmaker[AsyncSession]) -> list:
    async with session_factory() as session:
        return list(
            (await session.execute(text("SELECT * FROM audit_logs ORDER BY id"))).mappings()
        )


async def platform_audit_rows(session_factory: async_sessionmaker[AsyncSession]) -> list:
    async with session_factory() as session:
        return list(
            (
                await session.execute(text("SELECT * FROM platform_audit_logs ORDER BY id"))
            ).mappings()
        )


async def create_platform_user(session_factory: async_sessionmaker[AsyncSession]) -> int:
    async with session_factory() as session, session.begin():
        return (
            await session.execute(
                text(
                    "INSERT INTO platform_users (full_name, email, role) "
                    "VALUES ('Soporte', 'soporte@staysync.mx', 'support') RETURNING id"
                )
            )
        ).scalar_one()


async def test_record_in_a_rolled_back_transaction_leaves_nothing(
    app_session_factory, session_factory, hotel_id: int
):
    async with app_session_factory() as session:
        await session.begin()
        await PostgresTenantContext(session).activate(hotel_id)
        await SqlAlchemyAuditLog(session).record(user_entry(AuditActor.system()))
        await session.rollback()

    assert await audit_rows(session_factory) == []


async def test_record_in_a_failing_operation_leaves_nothing(
    app_session_factory, session_factory, hotel_id: int
):
    with pytest.raises(RuntimeError):
        async with app_session_factory() as session, session.begin():
            await PostgresTenantContext(session).activate(hotel_id)
            await SqlAlchemyAuditLog(session).record(user_entry(AuditActor.system()))
            raise RuntimeError("the operation failed")

    assert await audit_rows(session_factory) == []


async def test_record_in_a_committed_transaction_leaves_one_row_with_hotel_and_actor(
    app_session_factory, session_factory, hotel_id: int, create_user: CreateUser
):
    user_id = await create_user()
    async with app_session_factory() as session, session.begin():
        await PostgresTenantContext(session).activate(hotel_id)
        await SqlAlchemyAuditLog(session).record(user_entry(AuditActor.hotel_user(user_id), 9))

    [row] = await audit_rows(session_factory)
    assert row["hotel_id"] == hotel_id
    assert row["user_id"] == user_id
    assert row["platform_user_id"] is None
    assert (row["action"], row["entity_type"], row["entity_id"]) == ("create", "user", 9)
    assert row["old_values"] is None
    assert row["new_values"] == {"full_name": "Ana"}
    assert str(row["ip_address"]) == "203.0.113.7"


async def test_system_actor_has_no_user_columns(
    app_session_factory, session_factory, hotel_id: int
):
    async with app_session_factory() as session, session.begin():
        await PostgresTenantContext(session).activate(hotel_id)
        await SqlAlchemyAuditLog(session).record(user_entry(AuditActor.system()))

    [row] = await audit_rows(session_factory)
    assert row["user_id"] is None
    assert row["platform_user_id"] is None


async def test_a_hotel_cannot_see_the_audit_rows_of_another_hotel(
    app_session_factory, two_hotels: TwoHotels
):
    for hotel in (two_hotels.a, two_hotels.b):
        async with app_session_factory() as session, session.begin():
            await PostgresTenantContext(session).activate(hotel.hotel_id)
            await SqlAlchemyAuditLog(session).record(
                user_entry(AuditActor.hotel_user(hotel.manager.id), hotel.manager.id)
            )

    async with app_session_factory() as session, session.begin():
        await PostgresTenantContext(session).activate(two_hotels.a.hotel_id)
        visible = (await session.execute(text("SELECT hotel_id, user_id FROM audit_logs"))).all()
    assert visible == [(two_hotels.a.hotel_id, two_hotels.a.manager.id)]


@pytest.mark.parametrize(
    "statement", ["UPDATE audit_logs SET action = 'x'", "DELETE FROM audit_logs"]
)
async def test_app_role_cannot_update_or_delete_audit_rows(
    app_session_factory, hotel_id: int, statement: str
):
    async with app_session_factory() as session, session.begin():
        await PostgresTenantContext(session).activate(hotel_id)
        await SqlAlchemyAuditLog(session).record(user_entry(AuditActor.system()))

    with pytest.raises(DBAPIError, match="permission denied"):
        async with app_session_factory() as session, session.begin():
            await PostgresTenantContext(session).activate(hotel_id)
            await session.execute(text(statement))


async def test_platform_role_records_in_the_platform_log_and_in_a_hotel_log(
    platform_engine, session_factory, hotel_id: int
):
    platform_user_id = await create_platform_user(session_factory)
    platform_session_factory = async_sessionmaker(platform_engine, expire_on_commit=False)
    actor = AuditActor.platform_member(platform_user_id)

    async with platform_session_factory() as session, session.begin():
        await SqlAlchemyPlatformAuditLog(session).record(
            AuditEntry.of_change(
                actor=actor, action="support_access", entity_type="hotel", entity_id=hotel_id
            ),
            hotel_id=hotel_id,
        )
        await PostgresTenantContext(session).activate(hotel_id)
        await SqlAlchemyAuditLog(session).record(user_entry(actor))

    [platform_row] = await platform_audit_rows(session_factory)
    assert platform_row["platform_user_id"] == platform_user_id
    assert platform_row["hotel_id"] == hotel_id
    assert platform_row["action"] == "support_access"
    [hotel_row] = await audit_rows(session_factory)
    assert hotel_row["platform_user_id"] == platform_user_id
    assert hotel_row["hotel_id"] == hotel_id


async def test_platform_record_in_a_rolled_back_transaction_leaves_nothing(
    platform_engine, session_factory, hotel_id: int
):
    platform_session_factory = async_sessionmaker(platform_engine, expire_on_commit=False)
    async with platform_session_factory() as session:
        await session.begin()
        await SqlAlchemyPlatformAuditLog(session).record(
            user_entry(AuditActor.system(), hotel_id), hotel_id=hotel_id
        )
        await session.rollback()

    assert await platform_audit_rows(session_factory) == []


async def test_platform_log_rejects_a_hotel_user_actor(platform_engine):
    platform_session_factory = async_sessionmaker(platform_engine, expire_on_commit=False)
    async with platform_session_factory() as session, session.begin():
        with pytest.raises(ValueError):
            await SqlAlchemyPlatformAuditLog(session).record(user_entry(AuditActor.hotel_user(1)))


async def test_create_manager_command_writes_one_audit_row_without_secrets(
    session_factory, hotel_id: int
):
    password = "Sup3rSecretaXyz"

    result = await run_create_manager(password, email="ana@hotel.mx")

    assert result.exit_code == 0, result.output
    [row] = await audit_rows(session_factory)
    async with session_factory() as session:
        user_id = (await session.execute(text("SELECT id FROM users"))).scalar_one()
    assert row["hotel_id"] == hotel_id
    assert (row["action"], row["entity_type"], row["entity_id"]) == ("create", "user", user_id)
    assert row["user_id"] is None
    assert row["platform_user_id"] is None
    assert row["old_values"] is None
    assert row["new_values"] == {
        "full_name": "Ana López",
        "email": "ana@hotel.mx",
        "role": "manager",
        "location_id": None,
        "is_active": True,
    }
    assert_no_secrets(row, password)


async def test_failed_create_manager_command_writes_no_audit_row(
    session_factory, create_user: CreateUser, hotel_id: int
):
    await create_user(email="ana@hotel.mx")

    result = await run_create_manager("Secreta123", email="ana@hotel.mx")

    assert result.exit_code != 0
    assert await audit_rows(session_factory) == []


async def test_create_hotel_command_writes_one_platform_audit_row(session_factory):
    result = await asyncio.to_thread(
        runner.invoke, create_hotel_app, ["--name", "Hotel Nuevo", "--slug", "hotel-nuevo"]
    )

    assert result.exit_code == 0, result.output
    [row] = await platform_audit_rows(session_factory)
    async with session_factory() as session:
        new_hotel_id = (await session.execute(text("SELECT id FROM hotels"))).scalar_one()
    assert row["hotel_id"] == new_hotel_id
    assert row["entity_id"] == new_hotel_id
    assert (row["action"], row["entity_type"]) == ("hotel_created", "hotel")
    assert row["platform_user_id"] is None
    assert row["old_values"] is None
    assert row["new_values"] == {
        "name": "Hotel Nuevo",
        "slug": "hotel-nuevo",
        "timezone": "America/Mexico_City",
    }


async def test_duplicate_hotel_slug_writes_no_second_platform_audit_row(
    session_factory, create_hotel: CreateHotel
):
    await create_hotel("Hotel", TEST_HOTEL_SLUG)

    result = await asyncio.to_thread(
        runner.invoke, create_hotel_app, ["--name", "Otro", "--slug", TEST_HOTEL_SLUG]
    )

    assert result.exit_code != 0
    assert await platform_audit_rows(session_factory) == []


def assert_no_secrets(row, *secrets: str) -> None:
    serialized = json.dumps(
        {key: row[key] for key in ("old_values", "new_values")}, default=str
    ).lower()
    for forbidden in ("password", "hash", PASSWORD.lower(), *(s.lower() for s in secrets)):
        assert forbidden not in serialized
