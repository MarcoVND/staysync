"""HU-26: the rules of taking a cleaning task, the lists of the employee and the notice «Habitación sucia»."""

from collections.abc import Sequence

import pytest

from backend.application.cleaning import (
    DirtyRoomNotifier,
    ListMyCleaningTasks,
    ListPendingCleaningTasks,
    TakeCleaningTask,
    TakeCleaningTaskCommand,
)
from backend.domain.cleaning import (
    TASK_TAKEN_CODE,
    CleaningStaffMember,
    CleaningTaskFilters,
    TaskTaking,
    ensure_task_can_be_taken,
)
from backend.domain.enums import CleaningTaskStatus, StaffNotificationType
from backend.domain.errors import ConflictError, ResourceNotFoundError
from backend.domain.realtime import RealtimeEventName
from backend.domain.reservations import OpenedCleaningTask
from tests.unit.fakes import FakeClock, RecordingAuditLog
from tests.unit.test_cleaning_assignment import (
    CENTRO,
    NORTE,
    NOW,
    FakeTasks,
    RecordingNotifications,
    RecordingPush,
    task,
)

# --- The rules ---


def test_a_pending_task_nobody_has_can_be_taken_from_the_own_location():
    ensure_task_can_be_taken(task(), CENTRO)


@pytest.mark.parametrize(
    ("status", "assigned_to"),
    [
        (CleaningTaskStatus.ASSIGNED, 11),
        (CleaningTaskStatus.IN_PROGRESS, 11),
        (CleaningTaskStatus.DONE, 11),
        (CleaningTaskStatus.CANCELLED, None),
        (CleaningTaskStatus.PENDING, 11),
    ],
)
def test_a_task_somebody_has_or_that_is_over_is_taken_409(
    status: CleaningTaskStatus, assigned_to: int | None
):
    with pytest.raises(ConflictError) as error:
        ensure_task_can_be_taken(task(status, assigned_to), CENTRO)

    assert error.value.code == TASK_TAKEN_CODE
    assert error.value.message.endswith(".")


@pytest.mark.parametrize("employee_location", [NORTE, None])
def test_a_task_of_another_location_is_not_found_and_without_location_nothing_can_be_taken(
    employee_location: int | None,
):
    with pytest.raises(ResourceNotFoundError):
        ensure_task_can_be_taken(task(), employee_location)


# --- The use case ---


def command(task_id: int = 7, location_id: int | None = CENTRO) -> TakeCleaningTaskCommand:
    return TakeCleaningTaskCommand(
        hotel_id=1, task_id=task_id, user_id=10, user_location_id=location_id
    )


def use_case(tasks: FakeTasks, audit: RecordingAuditLog) -> TakeCleaningTask:
    return TakeCleaningTask(tasks, tasks, audit, FakeClock(NOW))


async def test_taking_a_task_saves_it_audits_it_and_announces_it():
    tasks, audit = FakeTasks(task()), RecordingAuditLog()

    result = await use_case(tasks, audit).execute(command())

    assert tasks.takings == [TaskTaking(7, 10, NOW)]
    assert tasks.locked == [7]
    [entry] = audit.entries
    assert (entry.action, entry.entity_id) == ("cleaning_task_taken", 7)
    assert entry.new_values is not None
    assert entry.new_values["assigned_by"] is None
    [event] = result.events
    assert event.name is RealtimeEventName.CLEANING_TASK_CHANGED
    assert (event.entity_id, event.status, event.location_ids) == (7, "assigned", (CENTRO,))


async def test_if_the_conditional_update_changes_nothing_the_answer_is_409_and_nothing_is_recorded():
    tasks, audit = FakeTasks(task()), RecordingAuditLog()
    tasks.can_take = False

    with pytest.raises(ConflictError) as error:
        await use_case(tasks, audit).execute(command())

    assert error.value.code == TASK_TAKEN_CODE
    assert audit.entries == []


async def test_a_task_that_does_not_exist_or_is_of_another_location_changes_nothing():
    for tasks, request in (
        (FakeTasks(None), command()),
        (FakeTasks(task()), command(location_id=NORTE)),
    ):
        audit = RecordingAuditLog()
        with pytest.raises(ResourceNotFoundError):
            await use_case(tasks, audit).execute(request)
        assert tasks.takings == []
        assert audit.entries == []


# --- The lists ---


class RecordingList:
    def __init__(self) -> None:
        self.filters: list[CleaningTaskFilters] = []

    async def execute(self, filters: CleaningTaskFilters) -> Sequence[object]:
        self.filters.append(filters)
        return []


async def test_pending_tasks_are_asked_for_the_location_and_without_location_nothing_is_asked():
    listing = RecordingList()
    pending = ListPendingCleaningTasks(listing)  # type: ignore[arg-type]

    assert await pending.execute(None) == []
    await pending.execute(CENTRO)

    assert listing.filters == [
        CleaningTaskFilters(location_id=CENTRO, status=CleaningTaskStatus.PENDING)
    ]


async def test_my_tasks_are_asked_by_the_assignee():
    listing = RecordingList()

    await ListMyCleaningTasks(listing).execute(10)  # type: ignore[arg-type]

    assert listing.filters == [CleaningTaskFilters(assignee_id=10)]


# --- The notice «Habitación sucia» ---


class StaffByLocation(FakeTasks):
    def __init__(self, staff: dict[int, list[int]]) -> None:
        super().__init__(None)
        self.staff = staff
        self.asked: list[int] = []

    async def list_staff(self, location_id: int) -> Sequence[CleaningStaffMember]:
        self.asked.append(location_id)
        return [
            CleaningStaffMember(id=user_id, full_name=f"E{user_id}", open_tasks=0)
            for user_id in self.staff.get(location_id, [])
        ]


async def test_every_employee_of_the_location_gets_the_notice_and_the_push_of_each_new_task():
    reader = StaffByLocation({CENTRO: [10, 11], NORTE: [20]})
    notifications, push = RecordingNotifications(), RecordingPush()
    new_tasks = [
        OpenedCleaningTask(1, 101, "101", CENTRO, "Centro"),
        OpenedCleaningTask(2, 102, "102", CENTRO, "Centro"),
        OpenedCleaningTask(3, 201, "201", NORTE, "Torre Norte"),
    ]

    await DirtyRoomNotifier(reader, notifications, push).notify(new_tasks)

    assert [(n.user_id, n.cleaning_task_id) for n in notifications.added] == [
        (10, 1), (11, 1), (10, 2), (11, 2), (20, 3),
    ]  # fmt: skip
    first = notifications.added[0]
    assert (first.type, first.title, first.room_id) == (
        StaffNotificationType.ROOM_DIRTY,
        "Habitación sucia",
        101,
    )
    assert "101" in (first.body or "") and "Centro" in (first.body or "")
    assert len(push.sent) == 5
    assert reader.asked == [CENTRO, NORTE]  # one query per location


async def test_without_new_tasks_or_without_staff_nobody_is_notified():
    reader = StaffByLocation({})
    notifications, push = RecordingNotifications(), RecordingPush()
    notifier = DirtyRoomNotifier(reader, notifications, push)

    await notifier.notify([])
    await notifier.notify([OpenedCleaningTask(1, 101, "101", CENTRO, "Centro")])

    assert notifications.added == []
    assert push.sent == []
