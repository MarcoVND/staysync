"""HU-25: the rules of assigning and reassigning cleaning tasks, and what the use cases ask of their ports."""

from collections.abc import Sequence
from datetime import UTC, datetime

import pytest

from backend.application.cleaning import (
    AssignCleaningTask,
    AssignCleaningTaskCommand,
    ListCleaningStaff,
    ListCleaningTasks,
)
from backend.domain.cleaning import (
    NOT_ASSIGNABLE_CODE,
    Assignment,
    CleaningStaffMember,
    CleaningTaskCard,
    CleaningTaskFilters,
    NewStaffNotification,
    StaffNotification,
    TaskTaking,
    TaskToAssign,
    ensure_assignee_can_clean,
    ensure_task_is_assignable,
)
from backend.domain.enums import CleaningTaskStatus, StaffNotificationType
from backend.domain.errors import ConflictError, FieldValidationError, ResourceNotFoundError
from backend.domain.locations import Location
from backend.domain.ports import (
    CleaningTaskReader,
    CleaningTaskRepository,
    PushNotifier,
    StaffNotificationRepository,
)
from backend.domain.realtime import RealtimeEventName
from backend.domain.users import User, UserRole
from tests.unit.fakes import (
    FakeClock,
    FakeHotelProfileReader,
    InMemoryLocationRepository,
    InMemoryUserRepository,
    RecordingAuditLog,
)

CENTRO = 1
NORTE = 2
NOW = datetime(2026, 1, 1, 8, 0, tzinfo=UTC)


def employee(
    user_id: int = 10,
    *,
    role: UserRole = UserRole.HOUSEKEEPING,
    location_id: int | None = CENTRO,
    is_active: bool = True,
) -> User:
    return User(
        id=user_id,
        hotel_id=1,
        full_name=f"Empleada {user_id}",
        email=f"e{user_id}@hotel.mx",
        password_hash=None,
        role=role,
        location_id=location_id,
        is_active=is_active,
    )


# --- The rules ---


@pytest.mark.parametrize("status", [CleaningTaskStatus.PENDING, CleaningTaskStatus.ASSIGNED])
def test_a_pending_task_is_assigned_and_an_assigned_one_is_reassigned(status: CleaningTaskStatus):
    ensure_task_is_assignable(status)


@pytest.mark.parametrize(
    "status",
    [CleaningTaskStatus.IN_PROGRESS, CleaningTaskStatus.DONE, CleaningTaskStatus.CANCELLED],
)
def test_a_task_that_started_or_ended_cannot_be_assigned(status: CleaningTaskStatus):
    with pytest.raises(ConflictError) as error:
        ensure_task_is_assignable(status)

    assert error.value.code == NOT_ASSIGNABLE_CODE
    assert error.value.message.endswith(".")


def test_an_active_housekeeping_employee_of_the_location_can_clean():
    ensure_assignee_can_clean(employee(), CENTRO)


@pytest.mark.parametrize(
    "assignee",
    [
        None,
        employee(location_id=NORTE),
        employee(is_active=False),
        employee(role=UserRole.RECEPTIONIST, location_id=CENTRO),
        employee(role=UserRole.MANAGER, location_id=None),
    ],
    ids=["unknown", "other-location", "inactive", "receptionist", "manager"],
)
def test_nobody_else_can_clean(assignee: User | None):
    with pytest.raises(FieldValidationError) as error:
        ensure_assignee_can_clean(assignee, CENTRO)

    assert error.value.field == "user_id"
    assert error.value.message.endswith(".")


# --- The use case ---


class FakeTasks(CleaningTaskRepository, CleaningTaskReader):
    def __init__(self, task: TaskToAssign | None) -> None:
        self.task = task
        self.assignments: list[Assignment] = []
        self.takings: list[TaskTaking] = []
        self.can_take = True  # False: the conditional update finds the task already taken
        self.locked: list[int] = []

    async def lock_for_assignment(self, task_id: int) -> TaskToAssign | None:
        self.locked.append(task_id)
        return self.task if self.task is not None and self.task.id == task_id else None

    async def assign(self, assignment: Assignment) -> None:
        self.assignments.append(assignment)

    async def take(self, taking: TaskTaking) -> bool:
        self.takings.append(taking)
        return self.can_take

    async def list_tasks(
        self, filters, finished_from, finished_until
    ) -> Sequence[CleaningTaskCard]:
        self.listed = (filters, finished_from, finished_until)
        return []

    async def get_task(self, task_id: int) -> CleaningTaskCard | None:
        assert self.task is not None
        return CleaningTaskCard(
            id=task_id,
            status=CleaningTaskStatus.ASSIGNED,
            room_id=self.task.room_id,
            room_code=self.task.room_code,
            location_id=self.task.location_id,
            location_name=self.task.location_name,
            created_at=NOW,
            assignee=None,
            assigned_by=None,
            assigned_at=None,
            started_at=None,
            finished_at=None,
        )

    async def list_staff(self, location_id: int) -> Sequence[CleaningStaffMember]:
        return [CleaningStaffMember(id=10, full_name="Empleada 10", open_tasks=2)]


class RecordingNotifications(StaffNotificationRepository):
    def __init__(self) -> None:
        self.added: list[NewStaffNotification] = []

    async def add(self, notification: NewStaffNotification) -> StaffNotification:
        self.added.append(notification)
        return StaffNotification(
            id=len(self.added),
            user_id=notification.user_id,
            type=notification.type,
            title=notification.title,
            body=notification.body,
            room_id=notification.room_id,
            cleaning_task_id=notification.cleaning_task_id,
        )


class RecordingPush(PushNotifier):
    def __init__(self) -> None:
        self.sent: list[StaffNotification] = []

    async def send(self, notification: StaffNotification) -> None:
        self.sent.append(notification)


def task(
    status: CleaningTaskStatus = CleaningTaskStatus.PENDING, assigned_to: int | None = None
) -> TaskToAssign:
    return TaskToAssign(
        id=7,
        status=status,
        assigned_to=assigned_to,
        room_id=70,
        room_code="101",
        location_id=CENTRO,
        location_name="Centro",
    )


class Setup:
    def __init__(self, current: TaskToAssign | None, *staff: User) -> None:
        self.tasks = FakeTasks(current)
        self.users = InMemoryUserRepository()
        self.users.users.update({user.id: user for user in staff})
        self.notifications = RecordingNotifications()
        self.push = RecordingPush()
        self.audit = RecordingAuditLog()
        self.use_case = AssignCleaningTask(
            self.tasks,
            self.tasks,
            self.users,
            self.notifications,
            self.push,
            self.audit,
            FakeClock(NOW),
        )

    def assign(self, assignee_id: int = 10, task_id: int = 7):
        return self.use_case.execute(
            AssignCleaningTaskCommand(
                hotel_id=1, task_id=task_id, assignee_id=assignee_id, assigned_by=3
            )
        )


async def test_assigning_a_pending_task_saves_notifies_audits_and_announces_it():
    setup = Setup(task(), employee())

    result = await setup.assign()

    assert setup.tasks.assignments == [Assignment(7, 10, 3, NOW)]
    assert setup.tasks.locked == [7]
    assert [
        (n.user_id, n.type, n.title, n.cleaning_task_id, n.room_id)
        for n in setup.notifications.added
    ] == [(10, StaffNotificationType.TASK_ASSIGNED, "Tarea asignada", 7, 70)]
    assert "101" in (setup.notifications.added[0].body or "")
    assert [n.id for n in setup.push.sent] == [1]
    [entry] = setup.audit.entries
    assert entry.action == "cleaning_task_assigned"
    assert entry.entity_id == 7
    event, notice = result.events
    assert event.name is RealtimeEventName.CLEANING_TASK_CHANGED
    assert (event.entity_id, event.room_id, event.status) == (7, 70, "assigned")
    assert event.location_ids == (CENTRO,)
    assert notice.name is RealtimeEventName.NOTIFICATION_CREATED
    assert (notice.entity_id, notice.user_id) == (1, 10)


async def test_reassigning_an_assigned_task_audits_it_as_a_reassignment():
    setup = Setup(task(CleaningTaskStatus.ASSIGNED, assigned_to=11), employee(10), employee(11))

    await setup.assign(10)

    assert setup.tasks.assignments == [Assignment(7, 10, 3, NOW)]
    assert setup.audit.entries[0].action == "cleaning_task_reassigned"
    assert setup.audit.entries[0].old_values is not None
    assert setup.audit.entries[0].old_values["assigned_to"] == 11


async def test_asking_again_for_the_same_employee_changes_nothing():
    setup = Setup(task(CleaningTaskStatus.ASSIGNED, assigned_to=10), employee(10))

    result = await setup.assign(10)

    assert result.events == ()
    assert setup.tasks.assignments == []
    assert setup.notifications.added == []
    assert setup.audit.entries == []


@pytest.mark.parametrize(
    "status",
    [CleaningTaskStatus.IN_PROGRESS, CleaningTaskStatus.DONE, CleaningTaskStatus.CANCELLED],
)
async def test_a_task_that_cannot_be_assigned_writes_nothing(status: CleaningTaskStatus):
    setup = Setup(task(status, assigned_to=10), employee(10), employee(11))

    with pytest.raises(ConflictError):
        await setup.assign(11)

    assert setup.tasks.assignments == []
    assert setup.notifications.added == []
    assert setup.audit.entries == []


async def test_an_employee_who_cannot_clean_it_writes_nothing():
    setup = Setup(task(), employee(10, location_id=NORTE))

    with pytest.raises(FieldValidationError):
        await setup.assign(10)
    with pytest.raises(FieldValidationError):
        await setup.assign(99)

    assert setup.tasks.assignments == []
    assert setup.notifications.added == []
    assert setup.push.sent == []


async def test_a_task_that_does_not_exist_is_not_found():
    with pytest.raises(ResourceNotFoundError):
        await Setup(None, employee()).assign(task_id=404)


# --- The lists ---


async def test_the_day_of_the_finished_tasks_is_the_day_of_the_hotel():
    tasks = FakeTasks(task())
    # 03:00 UTC of the 2nd is 21:00 of the 1st in Mexico City (UTC-6).
    use_case = ListCleaningTasks(
        tasks, FakeHotelProfileReader(), FakeClock(datetime(2026, 1, 2, 3, 0, tzinfo=UTC))
    )

    await use_case.execute(CleaningTaskFilters(location_id=CENTRO))

    filters, start, end = tasks.listed
    assert filters == CleaningTaskFilters(location_id=CENTRO)
    assert start.astimezone(UTC) == datetime(2026, 1, 1, 6, 0, tzinfo=UTC)
    assert end.astimezone(UTC) == datetime(2026, 1, 2, 6, 0, tzinfo=UTC)


async def test_the_staff_of_an_unknown_location_is_not_found():
    locations = InMemoryLocationRepository()
    locations.seed(Location(CENTRO, "Centro", None, True))
    use_case = ListCleaningStaff(FakeTasks(None), locations)

    assert [member.id for member in await use_case.execute(CENTRO)] == [10]
    with pytest.raises(ResourceNotFoundError):
        await use_case.execute(NORTE)
