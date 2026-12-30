from datetime import datetime

from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.enums import PlatformRole
from backend.domain.platform_users import NewPlatformUser, PlatformUser
from backend.domain.ports import PlatformUserRepository
from backend.infrastructure.database.models import PlatformUserModel


def _to_platform_user(model: PlatformUserModel) -> PlatformUser:
    return PlatformUser(
        id=model.id,
        full_name=model.full_name,
        email=model.email,
        role=model.role,
        is_active=model.is_active,
        mfa_enabled=model.mfa_enabled,
        password_hash=model.password_hash,
        encrypted_totp_secret=model.totp_secret,
    )


class SqlAlchemyPlatformUserRepository(PlatformUserRepository):
    """`platform_users`, with the role `staysync_platform`. The hotels API cannot read this table."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, user_id: int) -> PlatformUser | None:
        model = (
            await self._session.execute(
                select(PlatformUserModel)
                .where(PlatformUserModel.id == user_id)
                .execution_options(populate_existing=True)
            )
        ).scalar_one_or_none()
        return _to_platform_user(model) if model is not None else None

    async def get_by_email(self, normalized_email: str) -> PlatformUser | None:
        model = (
            await self._session.execute(
                select(PlatformUserModel)
                .where(func.lower(PlatformUserModel.email) == normalized_email)
                .execution_options(populate_existing=True)
            )
        ).scalar_one_or_none()
        return _to_platform_user(model) if model is not None else None

    async def add(self, new_user: NewPlatformUser) -> PlatformUser:
        model = PlatformUserModel(
            full_name=new_user.full_name, email=new_user.email, role=new_user.role
        )
        self._session.add(model)
        await self._session.flush()
        await self._session.refresh(model)
        return _to_platform_user(model)

    async def has_active_super_admin(self) -> bool:
        found = await self._session.execute(
            select(PlatformUserModel.id)
            .where(
                PlatformUserModel.role == PlatformRole.SUPER_ADMIN,
                PlatformUserModel.is_active.is_(True),
            )
            .limit(1)
        )
        return found.first() is not None

    async def update_last_login(self, user_id: int, logged_in_at: datetime) -> None:
        await self._session.execute(
            update(PlatformUserModel)
            .where(PlatformUserModel.id == user_id)
            .values(last_login_at=logged_in_at)
        )

    async def set_password_hash(self, user_id: int, password_hash: str) -> None:
        await self._session.execute(
            update(PlatformUserModel)
            .where(PlatformUserModel.id == user_id)
            .values(password_hash=password_hash)
        )

    async def store_pending_totp_secret(self, user_id: int, encrypted_secret: str) -> bool:
        result = await self._session.execute(
            update(PlatformUserModel)
            .where(PlatformUserModel.id == user_id, PlatformUserModel.mfa_enabled.is_(False))
            .values(totp_secret=encrypted_secret, totp_last_timecode=None)
            .returning(PlatformUserModel.id)
        )
        return result.first() is not None

    async def enable_mfa(self, user_id: int, encrypted_secret: str, timecode: int) -> bool:
        result = await self._session.execute(
            update(PlatformUserModel)
            .where(
                PlatformUserModel.id == user_id,
                PlatformUserModel.mfa_enabled.is_(False),
                PlatformUserModel.totp_secret == encrypted_secret,
            )
            .values(mfa_enabled=True, totp_last_timecode=timecode)
            .returning(PlatformUserModel.id)
        )
        return result.first() is not None

    async def accept_timecode(self, user_id: int, timecode: int) -> bool:
        result = await self._session.execute(
            update(PlatformUserModel)
            .where(
                PlatformUserModel.id == user_id,
                PlatformUserModel.mfa_enabled.is_(True),
                or_(
                    PlatformUserModel.totp_last_timecode.is_(None),
                    PlatformUserModel.totp_last_timecode < timecode,
                ),
            )
            .values(totp_last_timecode=timecode)
            .returning(PlatformUserModel.id)
        )
        return result.first() is not None

    async def disable_mfa(self, user_id: int) -> None:
        await self._session.execute(
            update(PlatformUserModel)
            .where(PlatformUserModel.id == user_id)
            .values(mfa_enabled=False, totp_secret=None, totp_last_timecode=None)
        )
