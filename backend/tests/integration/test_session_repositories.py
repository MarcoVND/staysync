"""The session repositories against PostgreSQL: user sessions (RLS) and platform sessions."""

from datetime import timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.application.sessions import RevokeAllSessions, SessionFamily, SessionLifecycle
from backend.domain.errors import InvalidSessionError, RefreshTokenReusedError
from backend.domain.sessions import NewSession, SessionPolicy
from backend.domain.tokens import TokenType
from backend.infrastructure.config import get_settings
from backend.infrastructure.database.session_repositories import (
    SqlAlchemyPlatformSessionRepository,
    SqlAlchemyUserSessionRepository,
)
from backend.infrastructure.database.tenant_context import PostgresTenantContext
from backend.infrastructure.security import JwtTokenService, Sha256TokenHasher
from tests.integration.conftest import CreateHotel, CreateUser
from tests.unit.fakes import FakeClock

POLICY = SessionPolicy(timedelta(minutes=30), timedelta(hours=12), timedelta(minutes=15))


def new_session(owner_id: int, clock: FakeClock, token_hash: str) -> NewSession:
    return NewSession(
        owner_id=owner_id,
        refresh_token_hash=token_hash,
        created_at=clock.now(),
        expires_at=clock.now() + timedelta(hours=12),
        user_agent="pytest",
        ip_address="10.1.2.3",
    )


async def create_platform_user(session_factory, email: str = "root@staysync.dev") -> int:
    async with session_factory() as session, session.begin():
        return (
            await session.execute(
                text(
                    "INSERT INTO platform_users (full_name, email, password_hash, role) "
                    "VALUES ('Root', :email, 'x', 'super_admin') RETURNING id"
                ),
                {"email": email},
            )
        ).scalar_one()


async def test_user_sessions_rotate_only_while_the_hash_matches(
    app_session_factory, create_user: CreateUser, hotel_id: int, clock: FakeClock
):
    user_id = await create_user()
    async with app_session_factory() as db, db.begin():
        await PostgresTenantContext(db).activate(hotel_id)
        repository = SqlAlchemyUserSessionRepository(db)
        session = await repository.add(new_session(user_id, clock, "hash-1"))

        assert session.owner_id == user_id and session.ip_address == "10.1.2.3"
        assert not await repository.rotate_refresh_token(session.id, "wrong", "hash-2", clock.now())
        assert await repository.rotate_refresh_token(session.id, "hash-1", "hash-2", clock.now())
        assert not await repository.rotate_refresh_token(
            session.id, "hash-1", "hash-3", clock.now()
        )
        stored = await repository.get_by_id(session.id)
        assert stored is not None and stored.has_refresh_token_hash("hash-2")

        await repository.revoke(session.id, clock.now())
        assert not await repository.rotate_refresh_token(
            session.id, "hash-2", "hash-4", clock.now()
        )


async def test_a_session_is_invisible_from_another_hotels_context(
    app_session_factory, create_user: CreateUser, create_hotel: CreateHotel, hotel_id: int, clock
):
    user_id = await create_user()
    other_hotel = await create_hotel("Otro Hotel", "otro-hotel")
    async with app_session_factory() as db, db.begin():
        await PostgresTenantContext(db).activate(hotel_id)
        session = await SqlAlchemyUserSessionRepository(db).add(new_session(user_id, clock, "h"))
    async with app_session_factory() as db, db.begin():
        await PostgresTenantContext(db).activate(other_hotel)
        repository = SqlAlchemyUserSessionRepository(db)

        assert await repository.get_by_id(session.id) is None
        assert await repository.revoke_all_for_owner(user_id, clock.now()) == 0


async def test_revoke_all_closes_the_open_sessions_of_one_hotel_user(
    app_session_factory: async_sessionmaker[AsyncSession],
    create_user: CreateUser,
    hotel_id: int,
    clock: FakeClock,
):
    ana = await create_user(email="ana@hotel.mx")
    beto = await create_user(email="beto@hotel.mx")
    async with app_session_factory() as db, db.begin():
        await PostgresTenantContext(db).activate(hotel_id)
        repository = SqlAlchemyUserSessionRepository(db)
        first = await repository.add(new_session(ana, clock, "a1"))
        await repository.add(new_session(ana, clock, "a2"))
        betos = await repository.add(new_session(beto, clock, "b1"))
        await repository.revoke(first.id, clock.now())  # already closed: not counted

        closed = await RevokeAllSessions(repository, clock).execute(ana)

        assert closed == 1
        assert (await repository.get_by_id(betos.id)).revoked_at is None  # type: ignore[union-attr]
        assert await RevokeAllSessions(repository, clock).execute(ana) == 0


async def test_platform_sessions_with_the_platform_role(
    platform_engine, session_factory, clock: FakeClock
):
    platform_session_factory = async_sessionmaker(platform_engine, expire_on_commit=False)
    root = await create_platform_user(session_factory)
    other = await create_platform_user(session_factory, "otro@staysync.dev")
    async with platform_session_factory() as db, db.begin():
        repository = SqlAlchemyPlatformSessionRepository(db)
        session = await repository.add(new_session(root, clock, "p1"))
        await repository.add(new_session(root, clock, "p2"))
        await repository.add(new_session(other, clock, "p3"))

        assert await repository.rotate_refresh_token(session.id, "p1", "p1b", clock.now())
        assert not await repository.rotate_refresh_token(session.id, "p1", "p1c", clock.now())
        assert await RevokeAllSessions(repository, clock).execute(root) == 2
        stored = await repository.get_by_id(session.id)
        assert stored is not None and stored.revoked_at == clock.now()
    async with session_factory() as db:
        open_sessions = (
            (
                await db.execute(
                    text("SELECT platform_user_id FROM platform_sessions WHERE revoked_at IS NULL")
                )
            )
            .scalars()
            .all()
        )
    assert list(open_sessions) == [other]


async def test_platform_lifecycle_end_to_end_with_the_database(
    platform_engine, session_factory, clock: FakeClock
):
    platform_session_factory = async_sessionmaker(platform_engine, expire_on_commit=False)
    root = await create_platform_user(session_factory)
    token_service = JwtTokenService(get_settings().require_token_secrets(), clock)

    def lifecycle(db: AsyncSession) -> SessionLifecycle:
        family = SessionFamily(TokenType.PLATFORM_ACCESS, TokenType.PLATFORM_REFRESH, POLICY)
        return SessionLifecycle(
            SqlAlchemyPlatformSessionRepository(db),
            token_service,
            Sha256TokenHasher(),
            clock,
            family,
        )

    async with platform_session_factory() as db, db.begin():
        opened = await lifecycle(db).open(root, "super_admin", None, "pytest", "10.0.0.9")
    old_refresh = opened.tokens.refresh_token

    async with platform_session_factory() as db, db.begin():
        service = lifecycle(db)
        claims = service.decode_refresh_token(old_refresh)
        session = await service.load_for_refresh(claims, old_refresh)
        rotated = await service.rotate(session, "super_admin", None)

    async with platform_session_factory() as db, db.begin():
        service = lifecycle(db)
        with pytest.raises(RefreshTokenReusedError):
            await service.load_for_refresh(claims, old_refresh)
    async with platform_session_factory() as db, db.begin():
        service = lifecycle(db)
        newest = service.decode_access_token(rotated.access_token)
        with pytest.raises(InvalidSessionError):
            await service.load_for_access(newest)


async def test_revoke_all_can_keep_one_session_open(
    app_session_factory: async_sessionmaker[AsyncSession],
    create_user: CreateUser,
    hotel_id: int,
    clock: FakeClock,
):
    ana = await create_user(email="ana@hotel.mx")
    async with app_session_factory() as db, db.begin():
        await PostgresTenantContext(db).activate(hotel_id)
        repository = SqlAlchemyUserSessionRepository(db)
        kept = await repository.add(new_session(ana, clock, "a1"))
        other = await repository.add(new_session(ana, clock, "a2"))

        closed = await RevokeAllSessions(repository, clock).execute(ana, except_session_id=kept.id)

        assert closed == 1
        assert (await repository.get_by_id(kept.id)).revoked_at is None  # type: ignore[union-attr]
        assert (await repository.get_by_id(other.id)).revoked_at is not None  # type: ignore[union-attr]
