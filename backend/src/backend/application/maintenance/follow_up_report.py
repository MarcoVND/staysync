from dataclasses import dataclass

from backend.application.maintenance.report_failure import ChangedMaintenanceReport
from backend.application.shared.require_found import require_found
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.enums import MaintenanceStatus, RoomStatus
from backend.domain.errors import ConflictError
from backend.domain.maintenance import (
    INVALID_REPORT_TRANSITION_CODE,
    ReportClosing,
    ReportToFollowUp,
    already_closed,
    ensure_can_close,
    ensure_can_start_repair,
    room_status_after_repair,
    validated_resolution_notes,
)
from backend.domain.ports import (
    AuditLog,
    Clock,
    MaintenanceReportCatalog,
    MaintenanceReportReader,
    MaintenanceReportRepository,
)
from backend.domain.realtime import RealtimeEvent


@dataclass(frozen=True, slots=True)
class StartRepairCommand:
    hotel_id: int
    report_id: int
    user_id: int
    ip_address: str | None = None


@dataclass(frozen=True, slots=True)
class CloseReportCommand:
    hotel_id: int
    report_id: int
    user_id: int
    resolution_notes: str
    ip_address: str | None = None


class StartRepair:
    """The manager takes an `open` report «En proceso» (HU-28).

    The report is locked; 409 `maintenance_report_invalid_transition` unless it is `open`. The audit log
    records `maintenance_report_started`. The room does not change.
    """

    def __init__(
        self,
        reports: MaintenanceReportRepository,
        catalog: MaintenanceReportCatalog,
        audit_log: AuditLog,
    ) -> None:
        self._reports = reports
        self._catalog = catalog
        self._audit_log = audit_log

    async def execute(self, command: StartRepairCommand) -> ChangedMaintenanceReport:
        report = require_found(
            "maintenance_report", await self._reports.lock_report(command.report_id)
        )
        ensure_can_start_repair(report.status)
        if not await self._reports.start_repair(report.id):
            raise ConflictError(INVALID_REPORT_TRANSITION_CODE, "El reporte ya cambió de estado.")
        await self._audit_log.record(
            AuditEntry.of_change(
                actor=AuditActor.hotel_user(command.user_id),
                action="maintenance_report_started",
                entity_type="maintenance_report",
                entity_id=report.id,
                old_values={"status": report.status},
                new_values={"status": MaintenanceStatus.IN_PROGRESS},
                ip_address=command.ip_address,
            )
        )
        event = RealtimeEvent.maintenance_report_changed(
            command.hotel_id,
            report.id,
            report.room.id,
            MaintenanceStatus.IN_PROGRESS,
            (report.room.location_id,),
        )
        changed = require_found("maintenance_report", await self._catalog.get(report.id))
        return ChangedMaintenanceReport(changed, (event,))


class CloseReport:
    """The manager closes a report with its notes, and the room is given back (HU-28).

    In the transaction of the request, in this order:
    1. the notes are checked (422) and the room and the report are locked; 409
       `maintenance_report_invalid_transition` if the report is already closed;
    2. the report becomes `closed` with who, when and how;
    3. if it blocked the room and no other open report does, the room recovers the status it really has
       (`room_status_after_repair`);
    4. the audit log records `maintenance_report_closed`.
    """

    def __init__(
        self,
        reports: MaintenanceReportRepository,
        reader: MaintenanceReportReader,
        catalog: MaintenanceReportCatalog,
        audit_log: AuditLog,
        clock: Clock,
    ) -> None:
        self._reports = reports
        self._reader = reader
        self._catalog = catalog
        self._audit_log = audit_log
        self._clock = clock

    async def execute(self, command: CloseReportCommand) -> ChangedMaintenanceReport:
        notes = validated_resolution_notes(command.resolution_notes)
        report = require_found(
            "maintenance_report", await self._reports.lock_report(command.report_id)
        )
        ensure_can_close(report.status)
        closing = ReportClosing(report.id, command.user_id, self._clock.now(), notes)
        if not await self._reports.close(closing):
            raise already_closed()
        room = report.room
        room_status = await self._room_status_after(report)
        if room_status is not room.status:
            await self._reports.set_room_status(room.id, room_status)
        await self._audit_log.record(
            AuditEntry.of_change(
                actor=AuditActor.hotel_user(command.user_id),
                action="maintenance_report_closed",
                entity_type="maintenance_report",
                entity_id=report.id,
                old_values={"status": report.status, "room_status": room.status},
                new_values={
                    "status": MaintenanceStatus.CLOSED,
                    "room_status": room_status,
                    "resolution_notes": notes,
                },
                ip_address=command.ip_address,
            )
        )
        locations = (room.location_id,)
        events = [
            RealtimeEvent.maintenance_report_changed(
                command.hotel_id, report.id, room.id, MaintenanceStatus.CLOSED, locations
            )
        ]
        if room_status is not room.status:
            events.append(
                RealtimeEvent.room_status_changed(command.hotel_id, room.id, room_status, locations)
            )
        changed = require_found("maintenance_report", await self._catalog.get(report.id))
        return ChangedMaintenanceReport(changed, tuple(events))

    async def _room_status_after(self, report: ReportToFollowUp) -> RoomStatus:
        room = report.room
        if not report.blocks_room or room.status is not RoomStatus.OUT_OF_SERVICE:
            return room.status
        if await self._reader.has_open_blocking_report(room.id):
            return room.status
        return room_status_after_repair(await self._reports.room_activity(room.id))
