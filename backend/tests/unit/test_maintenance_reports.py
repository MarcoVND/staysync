"""HU-28: the rules of the maintenance reports and what the use cases ask of their ports."""

from dataclasses import replace

import pytest

from backend.application.maintenance import (
    CloseReport,
    CloseReportCommand,
    ManagerNotifier,
    ReportFailure,
    ReportFailureCommand,
    StagedMaintenancePhotos,
    StartRepair,
    StartRepairCommand,
    StoreMaintenancePhoto,
)
from backend.domain.cleaning import NewStaffNotification, StaffNotification
from backend.domain.enums import CleaningTaskStatus, MaintenanceStatus, RoomStatus
from backend.domain.errors import ConflictError, FieldValidationError, ResourceNotFoundError
from backend.domain.maintenance import (
    INVALID_REPORT_TRANSITION_CODE,
    MAX_BODY_LENGTH,
    MAX_DESCRIPTION_LENGTH,
    MaintenancePerson,
    MaintenanceReport,
    MaintenanceRoom,
    NewMaintenanceReport,
    ReportClosing,
    ReportToFollowUp,
    RoomActivity,
    ensure_can_close,
    ensure_can_report_room,
    ensure_can_start_repair,
    maintenance_reported_notification,
    room_status_after_repair,
    validated_description,
    validated_resolution_notes,
)
from backend.domain.pagination import Page
from backend.domain.ports import (
    MaintenanceReportCatalog,
    MaintenanceReportReader,
    MaintenanceReportRepository,
    PushNotifier,
    StaffNotificationRepository,
)
from backend.domain.users import UserRole
from backend.infrastructure.storage import LocalFileStorage
from tests.unit.fakes import FakeClock, RecordingAuditLog
from tests.unit.test_cleaning_assignment import CENTRO, NOW
from tests.unit.test_maintenance_photo_use_cases import FakeProcessor

ROOM = MaintenanceRoom(70, "101", CENTRO, "Centro", RoomStatus.DIRTY)
ME = 10


# --- The rules ---


@pytest.mark.parametrize(
    ("has_guest", "cleaning", "expected"),
    [
        (True, None, RoomStatus.OCCUPIED),
        (True, CleaningTaskStatus.PENDING, RoomStatus.OCCUPIED),
        (False, CleaningTaskStatus.IN_PROGRESS, RoomStatus.CLEANING),
        (False, CleaningTaskStatus.ASSIGNED, RoomStatus.DIRTY),
        (False, CleaningTaskStatus.PENDING, RoomStatus.DIRTY),
        (False, None, RoomStatus.AVAILABLE),
    ],
)
def test_a_repaired_room_recovers_its_real_status(has_guest, cleaning, expected):
    assert room_status_after_repair(RoomActivity(has_guest, cleaning)) is expected


def test_the_texts_are_trimmed_required_and_short():
    assert validated_description("  Fuga  ") == "Fuga"
    assert validated_resolution_notes(" Listo ") == "Listo"
    for wrong in ("   ", "x" * (MAX_DESCRIPTION_LENGTH + 1)):
        with pytest.raises(FieldValidationError) as error:
            validated_description(wrong)
        assert error.value.field == "description"
        with pytest.raises(FieldValidationError) as error:
            validated_resolution_notes(wrong)
        assert error.value.field == "resolution_notes"


def test_the_cleaning_staff_only_reports_in_their_location():
    ensure_can_report_room(ROOM, UserRole.HOUSEKEEPING, CENTRO)
    ensure_can_report_room(ROOM, UserRole.RECEPTIONIST, None)
    for location in (CENTRO + 1, None):
        with pytest.raises(ResourceNotFoundError):
            ensure_can_report_room(ROOM, UserRole.HOUSEKEEPING, location)


def test_a_closed_room_cannot_be_reported():
    with pytest.raises(FieldValidationError) as error:
        ensure_can_report_room(replace(ROOM, is_active=False), UserRole.MANAGER, None)
    assert error.value.field == "room_id"


def test_the_transitions():
    ensure_can_start_repair(MaintenanceStatus.OPEN)
    ensure_can_close(MaintenanceStatus.OPEN)
    ensure_can_close(MaintenanceStatus.IN_PROGRESS)
    for check, status in (
        (ensure_can_start_repair, MaintenanceStatus.IN_PROGRESS),
        (ensure_can_start_repair, MaintenanceStatus.CLOSED),
        (ensure_can_close, MaintenanceStatus.CLOSED),
    ):
        with pytest.raises(ConflictError) as error:
            check(status)
        assert error.value.code == INVALID_REPORT_TRANSITION_CODE


def test_the_notice_fits_its_column():
    notice = maintenance_reported_notification(1, 5, ROOM, "x" * 900, True)
    assert notice.body is not None
    assert len(notice.body) == MAX_BODY_LENGTH
    assert notice.body.startswith("Habitación 101 · Centro (fuera de servicio): x")


# --- The use cases ---


class FakeReports(MaintenanceReportRepository, MaintenanceReportCatalog, MaintenanceReportReader):
    def __init__(
        self,
        room: MaintenanceRoom | None = ROOM,
        status: MaintenanceStatus = MaintenanceStatus.OPEN,
        blocks_room: bool = True,
        still_blocked: bool = False,
        activity: RoomActivity | None = None,
    ) -> None:
        self.room, self.status, self.blocks_room = room, status, blocks_room
        self.still_blocked, self.activity = still_blocked, activity or RoomActivity(False, None)
        self.added: list[NewMaintenanceReport] = []
        self.closings: list[ReportClosing] = []
        self.room_statuses: list[RoomStatus] = []
        self.can_change = True

    async def lock_room(self, room_id):
        return self.room

    async def lock_report(self, report_id):
        if self.room is None:
            return None
        return ReportToFollowUp(report_id, self.status, self.blocks_room, self.room)

    async def add(self, report):
        self.added.append(report)
        return 5

    async def start_repair(self, report_id):
        return self.can_change

    async def close(self, closing):
        self.closings.append(closing)
        return self.can_change

    async def room_activity(self, room_id):
        return self.activity

    async def set_room_status(self, room_id, status):
        self.room_statuses.append(status)

    async def has_open_blocking_report(self, room_id):
        return self.still_blocked

    async def find_photo_path(self, report_id):
        return None

    async def list_page(self, filters, page_request):
        return Page((), 0, 1, 20)

    async def get(self, report_id):
        assert self.room is not None
        return MaintenanceReport(
            report_id, self.room, "Fuga", self.status, self.blocks_room, False,
            MaintenancePerson(ME, "Mari"), NOW, None, None, None,
        )  # fmt: skip


class FakeManagers:
    """The only thing the notifier asks of the users: the page of active managers."""

    def __init__(self, *ids: int) -> None:
        self._ids = ids

    async def list_page(self, filters, page_request):
        assert (filters.role, filters.status) == (UserRole.MANAGER, "active")
        people = tuple(MaintenancePerson(user_id, "Gerente") for user_id in self._ids)
        return Page(people, len(people), 1, 100)


class RecordingNotices(StaffNotificationRepository, PushNotifier):
    def __init__(self) -> None:
        self.added: list[NewStaffNotification] = []
        self.sent: list[StaffNotification] = []

    async def add(self, notification):
        self.added.append(notification)
        return StaffNotification(
            len(self.added), notification.user_id, notification.type, notification.title,
            notification.body, notification.room_id, None,
        )  # fmt: skip

    async def send(self, notification):
        self.sent.append(notification)


@pytest.fixture
def photos(tmp_path) -> StagedMaintenancePhotos:
    return StagedMaintenancePhotos(
        StoreMaintenancePhoto(FakeProcessor(), LocalFileStorage(tmp_path))
    )


def failure(**changes) -> ReportFailureCommand:
    command = ReportFailureCommand(
        hotel_id=1, room_id=70, description=" Fuga ", blocks_room=True, photo=None,
        reported_by=ME, reporter_role=UserRole.HOUSEKEEPING, reporter_location_id=CENTRO,
    )  # fmt: skip
    return replace(command, **changes)


def report_failure(reports, photos, notices, audit, *managers: int) -> ReportFailure:
    notifier = ManagerNotifier(FakeManagers(*managers), notices, notices)
    return ReportFailure(reports, reports, photos, notifier, audit, FakeClock(NOW))


async def test_reporting_blocks_the_room_notifies_the_other_managers_audits_and_announces(photos):
    reports, notices, audit = FakeReports(), RecordingNotices(), RecordingAuditLog()

    result = await report_failure(reports, photos, notices, audit, 1, ME, 2).execute(failure())

    assert reports.added == [NewMaintenanceReport(70, ME, "Fuga", None, True, NOW)]
    assert reports.room_statuses == [RoomStatus.OUT_OF_SERVICE]
    assert [notice.user_id for notice in notices.added] == [1, 2]
    assert [notice.user_id for notice in notices.sent] == [1, 2]
    assert [entry.action for entry in audit.entries] == ["maintenance_reported"]
    assert {notice.maintenance_report_id for notice in notices.added} == {result.report.id}
    changes, personal = result.events[:2], result.events[2:]
    assert [(event.name.value, event.status, event.location_ids) for event in changes] == [
        ("maintenance_report.changed", "open", (CENTRO,)),
        ("room.status_changed", "out_of_service", (CENTRO,)),
    ]
    assert [(event.name.value, event.user_id) for event in personal] == [
        ("notification.created", 1),
        ("notification.created", 2),
    ]


async def test_a_failure_that_does_not_block_leaves_the_room_as_it_is(photos):
    reports = FakeReports()
    use_case = report_failure(reports, photos, RecordingNotices(), RecordingAuditLog())

    result = await use_case.execute(failure(blocks_room=False))

    assert reports.room_statuses == []
    assert len(result.events) == 1


async def test_nothing_is_stored_when_a_rule_fails(photos, tmp_path):
    notices, audit = RecordingNotices(), RecordingAuditLog()
    for reports, command, error in (
        (FakeReports(), failure(description=" ", photo=b"x"), FieldValidationError),
        (FakeReports(room=None), failure(photo=b"x"), ResourceNotFoundError),
        (FakeReports(), failure(photo=b"x", reporter_location_id=99), ResourceNotFoundError),
    ):
        with pytest.raises(error):
            await report_failure(reports, photos, notices, audit, 1).execute(command)
        assert reports.added == []
    assert list(tmp_path.rglob("*.jpg")) == []
    assert (notices.added, audit.entries) == ([], [])


async def test_a_photo_is_kept_only_if_the_commit_confirms_it(photos, tmp_path):
    use_case = report_failure(FakeReports(), photos, RecordingNotices(), RecordingAuditLog())

    await use_case.execute(failure(photo=b"lost"))
    await photos.discard_unconfirmed()
    assert list(tmp_path.rglob("*.jpg")) == []

    await use_case.execute(failure(photo=b"saved"))
    photos.confirm()
    await photos.discard_unconfirmed()
    assert len(list(tmp_path.rglob("*.jpg"))) == 1


async def test_starting_the_repair_and_a_lost_race():
    reports, audit = FakeReports(), RecordingAuditLog()

    result = await StartRepair(reports, reports, audit).execute(StartRepairCommand(1, 5, 1))

    assert [entry.action for entry in audit.entries] == ["maintenance_report_started"]
    assert [event.status for event in result.events] == ["in_progress"]
    reports.can_change = False
    with pytest.raises(ConflictError):
        await StartRepair(reports, reports, audit).execute(StartRepairCommand(1, 5, 1))
    assert len(audit.entries) == 1


BLOCKED = replace(ROOM, status=RoomStatus.OUT_OF_SERVICE)


@pytest.mark.parametrize(
    ("reports", "expected"),
    [
        (FakeReports(BLOCKED), [RoomStatus.AVAILABLE]),
        (
            FakeReports(BLOCKED, activity=RoomActivity(False, CleaningTaskStatus.PENDING)),
            [RoomStatus.DIRTY],
        ),
        (FakeReports(BLOCKED, still_blocked=True), []),
        (FakeReports(BLOCKED, blocks_room=False), []),
        (FakeReports(ROOM), []),
    ],
    ids=["free", "dirty", "another-report-blocks", "it-did-not-block", "not-out-of-service"],
)
async def test_closing_gives_the_room_back_only_when_nothing_blocks_it(reports, expected):
    audit = RecordingAuditLog()
    use_case = CloseReport(reports, reports, reports, audit, FakeClock(NOW))

    result = await use_case.execute(CloseReportCommand(1, 5, 1, " Listo "))

    assert reports.closings == [ReportClosing(5, 1, NOW, "Listo")]
    assert reports.room_statuses == expected
    assert len(result.events) == 1 + len(expected)
    assert [entry.action for entry in audit.entries] == ["maintenance_report_closed"]


async def test_closing_twice_or_without_notes_changes_nothing():
    closed, lost = FakeReports(status=MaintenanceStatus.CLOSED), FakeReports()
    lost.can_change = False
    audit = RecordingAuditLog()
    for reports, notes, error in (
        (closed, "Listo", ConflictError),
        (lost, "Listo", ConflictError),
        (FakeReports(), "  ", FieldValidationError),
    ):
        with pytest.raises(error):
            await CloseReport(reports, reports, reports, audit, FakeClock(NOW)).execute(
                CloseReportCommand(1, 5, 1, notes)
            )
        assert reports.room_statuses == []
    assert audit.entries == []
