from collections.abc import Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import Row, Select, and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from backend.domain.cleaning import (
    FINISHED_STATUS,
    OPEN_STATUSES,
    CleaningPerson,
    CleaningStaffMember,
    CleaningTaskCard,
    CleaningTaskFilters,
)
from backend.domain.ports import CleaningTaskReader
from backend.domain.users import UserRole
from backend.infrastructure.database.models import (
    CleaningTaskModel,
    LocationModel,
    RoomModel,
    UserModel,
)


class SqlAlchemyCleaningTaskReader(CleaningTaskReader):
    """The cleaning screen in the transaction of the request; row-level security does the filtering by hotel.

    One query for all the cards (the room, the location, the assignee and who assigned are joined in) and one
    for the staff with their open tasks counted, never one query per task.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_tasks(
        self, filters: CleaningTaskFilters, finished_from: datetime, finished_until: datetime
    ) -> Sequence[CleaningTaskCard]:
        visible = or_(
            CleaningTaskModel.status.in_(OPEN_STATUSES),
            and_(
                CleaningTaskModel.status == FINISHED_STATUS,
                CleaningTaskModel.finished_at >= finished_from,
                CleaningTaskModel.finished_at < finished_until,
            ),
        )
        query = self._cards_query().where(visible)
        if filters.location_id is not None:
            query = query.where(RoomModel.location_id == filters.location_id)
        if filters.status is not None:
            query = query.where(CleaningTaskModel.status == filters.status)
        if filters.assignee_id is not None:
            query = query.where(CleaningTaskModel.assigned_to == filters.assignee_id)
        rows = await self._session.execute(
            query.order_by(CleaningTaskModel.created_at, CleaningTaskModel.id)
        )
        return [_to_card(row) for row in rows]

    async def get_task(self, task_id: int) -> CleaningTaskCard | None:
        row = (
            await self._session.execute(self._cards_query().where(CleaningTaskModel.id == task_id))
        ).one_or_none()
        return _to_card(row) if row is not None else None

    def _cards_query(self) -> Select[Any]:
        assignee = aliased(UserModel)
        assigner = aliased(UserModel)
        return (
            select(
                CleaningTaskModel.id,
                CleaningTaskModel.status,
                CleaningTaskModel.room_id,
                RoomModel.code.label("room_code"),
                RoomModel.location_id,
                LocationModel.name.label("location_name"),
                CleaningTaskModel.created_at,
                CleaningTaskModel.assigned_to,
                assignee.full_name.label("assignee_name"),
                CleaningTaskModel.assigned_by,
                assigner.full_name.label("assigner_name"),
                CleaningTaskModel.assigned_at,
                CleaningTaskModel.started_at,
                CleaningTaskModel.finished_at,
            )
            .join(RoomModel, RoomModel.id == CleaningTaskModel.room_id)
            .join(LocationModel, LocationModel.id == RoomModel.location_id)
            .outerjoin(assignee, assignee.id == CleaningTaskModel.assigned_to)
            .outerjoin(assigner, assigner.id == CleaningTaskModel.assigned_by)
        )

    async def list_staff(self, location_id: int) -> Sequence[CleaningStaffMember]:
        open_tasks = func.count(CleaningTaskModel.id)
        rows = await self._session.execute(
            select(UserModel.id, UserModel.full_name, open_tasks.label("open_tasks"))
            .outerjoin(
                CleaningTaskModel,
                and_(
                    CleaningTaskModel.assigned_to == UserModel.id,
                    CleaningTaskModel.status.in_(OPEN_STATUSES),
                ),
            )
            .where(
                UserModel.role == UserRole.HOUSEKEEPING,
                UserModel.is_active.is_(True),
                UserModel.location_id == location_id,
            )
            .group_by(UserModel.id, UserModel.full_name)
            .order_by(func.lower(UserModel.full_name), UserModel.id)
        )
        return [
            CleaningStaffMember(id=row.id, full_name=row.full_name, open_tasks=row.open_tasks)
            for row in rows
        ]


def _person(user_id: int | None, full_name: str | None) -> CleaningPerson | None:
    if user_id is None or full_name is None:
        return None
    return CleaningPerson(id=user_id, full_name=full_name)


def _to_card(row: Row[Any]) -> CleaningTaskCard:
    return CleaningTaskCard(
        id=row.id,
        status=row.status,
        room_id=row.room_id,
        room_code=row.room_code,
        location_id=row.location_id,
        location_name=row.location_name,
        created_at=row.created_at,
        assignee=_person(row.assigned_to, row.assignee_name),
        assigned_by=_person(row.assigned_by, row.assigner_name),
        assigned_at=row.assigned_at,
        started_at=row.started_at,
        finished_at=row.finished_at,
    )


__all__ = ["SqlAlchemyCleaningTaskReader"]
