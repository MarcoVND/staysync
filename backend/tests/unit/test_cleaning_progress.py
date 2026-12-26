"""HU-27: the rules of starting and finishing a cleaning task and what the use cases ask of their ports."""

from datetime import timedelta

import pytest

from backend.application.cleaning import (
    CleaningProgressCommand,
    FinishCleaningTask,
    GetMyCleaningTask,
    StartCleaningTask,
)
from backend.domain.cleaning import (
    INVALID_TRANSITION_CODE,
    CleaningFinish,
    CleaningPerson,
    CleaningStart,
    CleaningTaskCard,
    TaskInProgress,
    ensure_can_finish,
    ensure_can_start,
    ensure_task_belongs_to,
    finish_time,
    room_status_after_cleaning,
    room_status_while_cleaning,
)
from backend.domain.enums import CleaningTaskStatus, RoomStatus
from backend.domain.errors import ConflictError, ResourceNotFoundError
from backend.domain.ports import (
    CleaningProgressRepository,
    CleaningTaskReader,
    MaintenanceReportReader,
)
from backend.domain.realtime import RealtimeEventName
from tests.unit.fakes import FakeClock, RecordingAuditLog
from tests.unit.test_cleaning_assignment import CENTRO, NOW

ME = 10
STARTED = NOW - timedelta(minutes=20)


def in_progress_task(
    status: CleaningTaskStatus = CleaningTaskStatus.ASSIGNED, assigned_to: int | None = ME
) -> TaskInProgress:
    return TaskInProgress(
        id=7,
        status=status,
        assigned_to=assigned_to,
        started_at=STARTED if status is CleaningTaskStatus.IN_PROGRESS else None,
        room_id=70,
        room_code="101",
        room_status=RoomStatus.DIRTY,
        location_id=CENTRO,
    )


# --- The rules ---


def test_only_an_assigned_task_can_start_and_only_one_in_progress_can_finish():
    ensure_can_start(CleaningTaskStatus.ASSIGNED)
    ensure_can_finish(CleaningTaskStatus.IN_PROGRESS)


@pytest.mark.parametrize(
    "status",
    [
        CleaningTaskStatus.PENDING,
        CleaningTaskStatus.IN_PROGRESS,
        CleaningTaskStatus.DONE,
        CleaningTaskStatus.CANCELLED,
    ],
)
def test_starting_from_any_other_status_is_409_with_a_spanish_message(status: CleaningTaskStatus):
    with pytest.raises(ConflictError) as error:
        ensure_can_start(status)

    assert error.value.code == INVALID_TRANSITION_CODE
    assert error.value.message.endswith(".")


@pytest.mark.parametrize(
    "status",
    [
        CleaningTaskStatus.PENDING,
        CleaningTaskStatus.ASSIGNED,
        CleaningTaskStatus.DONE,
        CleaningTaskStatus.CANCELLED,
    ],
)
def test_finishing_from_any_other_status_is_409_with_a_spanish_message(status: CleaningTaskStatus):
    with pytest.raises(ConflictError) as error:
        ensure_can_finish(status)

    assert error.value.code == INVALID_TRANSITION_CODE
    assert error.value.message.endswith(".")


@pytest.mark.parametrize("assigned_to", [11, None])
def test_a_task_that_is_not_mine_is_not_found(assigned_to: int | None):
    with pytest.raises(ResourceNotFoundError):
        ensure_task_belongs_to(in_progress_task(assigned_to=assigned_to), ME)


def test_my_task_is_found():
    ensure_task_belongs_to(in_progress_task(), ME)


def test_the_room_is_available_unless_an_open_report_blocks_it():
    assert room_status_after_cleaning(False) is RoomStatus.AVAILABLE
    assert room_status_after_cleaning(True) is RoomStatus.OUT_OF_SERVICE


def test_a_blocked_room_stays_out_of_service_while_it_is_cleaned():
    assert room_status_while_cleaning(False) is RoomStatus.CLEANING
    assert room_status_while_cleaning(True) is RoomStatus.OUT_OF_SERVICE


def test_the_finish_is_never_before_the_start():
    assert finish_time(NOW, STARTED) == NOW
    assert finish_time(NOW, None) == NOW
    assert finish_time(STARTED, NOW) == NOW  # the clock stepped back


# --- The use cases ---


class FakeProgress(CleaningProgressRepository, CleaningTaskReader):
    def __init__(self, task: TaskInProgress | None) -> None:
        self.task = task
        self.starts: list[CleaningStart] = []
        self.finishes: list[CleaningFinish] = []
        self.can_change = True  # False: the conditional update finds the task already moved

    async def lock_for_progress(self, task_id: int) -> TaskInProgress | None:
        return self.task if self.task is not None and self.task.id == task_id else None

    async def start(self, start: CleaningStart) -> bool:
        self.starts.append(start)
        return self.can_change

    async def finish(self, finish: CleaningFinish) -> bool:
        self.finishes.append(finish)
        return self.can_change

    async def list_tasks(self, filters, finished_from, finished_until):
        return []

    async def get_task(self, task_id: int) -> CleaningTaskCard | None:
        assert self.task is not None
        return CleaningTaskCard(
            id=task_id,
            status=self.task.status,
            room_id=self.task.room_id,
            room_code=self.task.room_code,
            location_id=self.task.location_id,
            location_name="Centro",
            created_at=NOW,
            assignee=CleaningPerson(ME, "Empleada 10"),
            assigned_by=None,
            assigned_at=NOW,
            started_at=None,
            finished_at=None,
        )

    async def list_staff(self, location_id: int):
        return []


class FakeReports(MaintenanceReportReader):
    def __init__(self, blocking: bool) -> None:
        self.blocking = blocking

    async def has_open_blocking_report(self, room_id: int) -> bool:
        return self.blocking

    async def find_photo_path(self, report_id: int) -> str | None:
        return None


def command(user_id: int = ME) -> CleaningProgressCommand:
    return CleaningProgressCommand(hotel_id=1, task_id=7, user_id=user_id)


async def test_starting_saves_audits_and_announces_the_room_and_the_task_for_their_location():
    progress, audit = FakeProgress(in_progress_task()), RecordingAuditLog()

    result = await StartCleaningTask(
        progress, progress, FakeReports(False), audit, FakeClock(NOW)
    ).execute(command())

    assert progress.starts == [CleaningStart(7, 70, ME, NOW)]
    assert result.room_status is RoomStatus.CLEANING
    [entry] = audit.entries
    assert (entry.action, entry.entity_id) == ("cleaning_task_started", 7)
    room_event, task_event = result.events
    assert room_event.name is RealtimeEventName.ROOM_STATUS_CHANGED
    assert (room_event.entity_id, room_event.status, room_event.location_ids) == (
        70,
        "cleaning",
        (CENTRO,),
    )
    assert task_event.name is RealtimeEventName.CLEANING_TASK_CHANGED
    assert (task_event.entity_id, task_event.status, task_event.location_ids) == (
        7,
        "in_progress",
        (CENTRO,),
    )


async def test_starting_in_a_blocked_room_keeps_it_out_of_service():
    progress, audit = FakeProgress(in_progress_task()), RecordingAuditLog()
    use_case = StartCleaningTask(progress, progress, FakeReports(True), audit, FakeClock(NOW))

    result = await use_case.execute(command())

    assert progress.starts == [CleaningStart(7, 70, ME, NOW, RoomStatus.OUT_OF_SERVICE)]
    assert result.room_status is RoomStatus.OUT_OF_SERVICE
    assert result.events[0].status == "out_of_service"


@pytest.mark.parametrize("blocking", [False, True])
async def test_finishing_leaves_the_room_available_or_out_of_service_if_a_report_blocks_it(
    blocking: bool,
):
    progress = FakeProgress(in_progress_task(CleaningTaskStatus.IN_PROGRESS))
    audit = RecordingAuditLog()
    use_case = FinishCleaningTask(progress, progress, FakeReports(blocking), audit, FakeClock(NOW))

    result = await use_case.execute(command())

    expected = RoomStatus.OUT_OF_SERVICE if blocking else RoomStatus.AVAILABLE
    assert progress.finishes == [CleaningFinish(7, 70, ME, NOW, expected)]
    assert result.room_status is expected
    [entry] = audit.entries
    assert entry.action == "cleaning_task_finished"
    assert entry.new_values is not None
    assert (entry.new_values["room_status"], entry.new_values["finished_at"]) == (
        expected.value,
        NOW.isoformat(),
    )
    room_event, task_event = result.events
    assert (room_event.status, room_event.location_ids) == (expected.value, (CENTRO,))
    assert (task_event.status, task_event.location_ids) == ("done", (CENTRO,))


async def test_a_task_that_is_not_mine_or_does_not_exist_changes_nothing():
    for task, user in ((None, ME), (in_progress_task(), 99)):
        progress, audit = FakeProgress(task), RecordingAuditLog()
        with pytest.raises(ResourceNotFoundError):
            await StartCleaningTask(
                progress, progress, FakeReports(False), audit, FakeClock(NOW)
            ).execute(command(user))
        assert progress.starts == []
        assert audit.entries == []


async def test_an_invalid_transition_or_a_lost_race_is_409_and_records_nothing():
    wrong_status = FakeProgress(in_progress_task(CleaningTaskStatus.IN_PROGRESS))
    lost_race = FakeProgress(in_progress_task())
    lost_race.can_change = False

    for progress in (wrong_status, lost_race):
        audit = RecordingAuditLog()
        with pytest.raises(ConflictError) as error:
            await StartCleaningTask(
                progress, progress, FakeReports(False), audit, FakeClock(NOW)
            ).execute(command())
        assert error.value.code == INVALID_TRANSITION_CODE
        assert audit.entries == []
    assert wrong_status.starts == []


async def test_finishing_a_task_that_was_not_started_is_409():
    progress, audit = FakeProgress(in_progress_task()), RecordingAuditLog()
    use_case = FinishCleaningTask(progress, progress, FakeReports(False), audit, FakeClock(NOW))

    with pytest.raises(ConflictError) as error:
        await use_case.execute(command())

    assert error.value.code == INVALID_TRANSITION_CODE
    assert progress.finishes == []


async def test_the_detail_is_only_for_the_assignee():
    progress = FakeProgress(in_progress_task())

    assert (await GetMyCleaningTask(progress).execute(7, ME)).id == 7
    with pytest.raises(ResourceNotFoundError):
        await GetMyCleaningTask(progress).execute(7, 99)
