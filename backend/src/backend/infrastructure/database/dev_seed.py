"""Development data: two hotels, users of the three roles and a platform super admin.

Idempotent: whatever already exists (found by slug, location name or email) is left untouched.
It runs with the schema OWNER, because the admin panel role cannot create locations.
"""

from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.enums import PlatformRole
from backend.domain.hotels import DEFAULT_HOTEL_TIMEZONE
from backend.domain.ports import PasswordHasher
from backend.domain.users import UserRole
from backend.infrastructure.database.models import (
    LocationModel,
    PlatformUserModel,
    UserModel,
)
from backend.infrastructure.database.repositories import SqlAlchemyHotelRepository
from backend.infrastructure.database.tenant_context import PostgresTenantContext

DEV_PASSWORD = "StaySync-Dev-2026"


@dataclass(frozen=True, slots=True)
class DevHotel:
    name: str
    slug: str
    email_domain: str
    locations: tuple[tuple[str, str], ...]  # (name, address)


@dataclass(frozen=True, slots=True)
class DevAccount:
    email: str
    role: str
    scope: str


DEV_HOTELS = (
    DevHotel(
        name="Hotel Real del Gorrión",
        slug="real-del-gorrion",
        email_domain="gorrion.staysync.dev",
        locations=(
            ("Gorrión Centro", "Calle Hidalgo 100, Centro"),
            ("Gorrión Jardín", "Avenida de los Jardines 25"),
        ),
    ),
    DevHotel(
        name="Hotel Demo",
        slug="hotel-demo",
        email_domain="demo.staysync.dev",
        locations=(("Sede Principal", "Avenida Demo 1"),),
    ),
)
PLATFORM_SUPER_ADMIN_EMAIL = "admin@staysync.dev"


async def _user_exists(session: AsyncSession, email: str) -> bool:
    found = await session.execute(select(UserModel.id).where(func.lower(UserModel.email) == email))
    return found.first() is not None


async def _seed_hotel(
    session: AsyncSession, hotel: DevHotel, password_hash: str
) -> list[DevAccount]:
    hotels = SqlAlchemyHotelRepository(session)
    hotel_id = await hotels.find_id_by_slug(hotel.slug)
    if hotel_id is None:
        hotel_id = await hotels.provision(hotel.name, hotel.slug, DEFAULT_HOTEL_TIMEZONE)
    await PostgresTenantContext(session).activate(hotel_id)

    location_ids: list[int] = []
    for name, address in hotel.locations:
        location_id = (
            await session.execute(select(LocationModel.id).where(LocationModel.name == name))
        ).scalar_one_or_none()
        if location_id is None:
            location = LocationModel(name=name, address=address)
            session.add(location)
            await session.flush()
            location_id = location.id
        location_ids.append(location_id)

    people = (
        ("Gerente", f"gerente@{hotel.email_domain}", UserRole.MANAGER, None),
        ("Recepción", f"recepcion@{hotel.email_domain}", UserRole.RECEPTIONIST, None),
        ("Limpieza", f"limpieza@{hotel.email_domain}", UserRole.HOUSEKEEPING, location_ids[0]),
    )
    accounts: list[DevAccount] = []
    for label, email, role, location_id in people:
        if not await _user_exists(session, email):
            session.add(
                UserModel(
                    full_name=f"{label} {hotel.name}",
                    email=email,
                    password_hash=password_hash,
                    role=role,
                    location_id=location_id,
                )
            )
        accounts.append(DevAccount(email=email, role=role.value, scope=hotel.slug))
    await session.flush()
    return accounts


async def _seed_platform_super_admin(session: AsyncSession, password_hash: str) -> DevAccount:
    existing = await session.execute(
        select(PlatformUserModel.id).where(
            func.lower(PlatformUserModel.email) == PLATFORM_SUPER_ADMIN_EMAIL
        )
    )
    if existing.first() is None:
        session.add(
            PlatformUserModel(
                full_name="Administrador StaySync",
                email=PLATFORM_SUPER_ADMIN_EMAIL,
                password_hash=password_hash,
                role=PlatformRole.SUPER_ADMIN,
            )
        )
        await session.flush()
    return DevAccount(
        email=PLATFORM_SUPER_ADMIN_EMAIL, role=PlatformRole.SUPER_ADMIN.value, scope="plataforma"
    )


async def seed_development_data(
    session: AsyncSession, password_hasher: PasswordHasher
) -> list[DevAccount]:
    password_hash = password_hasher.hash(DEV_PASSWORD)
    accounts: list[DevAccount] = []
    for hotel in DEV_HOTELS:
        accounts.extend(await _seed_hotel(session, hotel, password_hash))
    accounts.append(await _seed_platform_super_admin(session, password_hash))
    return accounts
